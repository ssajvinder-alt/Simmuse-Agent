"""Campaign builder, audience segmentation and the paced, consent-checked sender.

Audience rule: only contacts with ``consent_status == 'opted_in'`` are ever eligible. The
consent state is evaluated again, from the database, immediately before each individual send,
so an opt-out that arrives mid-campaign stops that contact's message.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime
from typing import Any, Optional
from zoneinfo import ZoneInfo

from plugins.whatsapp_marketing import compliance, config, contacts, graph, store, templates

STATUSES = ("draft", "scheduled", "running", "paused", "completed", "cancelled")
TICK_LEASE_KEY = "tick_lease"
_PLACEHOLDER = re.compile(r"\{([a-zA-Z0-9_.]+)(?:\|([^}]*))?\}")


def _sleep(seconds: float) -> None:  # seam for tests
    time.sleep(seconds)


# --- segmentation -------------------------------------------------------------

def _matches(contact: dict[str, Any], segment: dict[str, Any]) -> bool:
    tags = set(contact["tags"])
    if segment.get("tags_any") and not tags & {t.lower() for t in segment["tags_any"]}:
        return False
    if segment.get("tags_all") and not {t.lower() for t in segment["tags_all"]} <= tags:
        return False
    if segment.get("exclude_tags") and tags & {t.lower() for t in segment["exclude_tags"]}:
        return False
    for key, want in (segment.get("attrs") or {}).items():
        if str(contact["attrs"].get(key, "")).strip().lower() != str(want).strip().lower():
            return False
    if segment.get("created_after") and contact["created_at"] < float(segment["created_after"]):
        return False
    return True


def audience(segment: Optional[dict[str, Any]] = None, list_id: Optional[int] = None,
             now: Optional[float] = None) -> dict[str, Any]:
    """Resolve a segment to ``{eligible: [contacts], excluded: {reason: n}}``. Contacts matching the
    segment but not messageable are counted by reason, never returned."""
    segment = segment or {}
    now = store.now() if now is None else now
    list_ids = [int(i) for i in ([list_id] if list_id else []) + list(segment.get("list_ids") or [])]
    with store.connect() as conn:
        if list_ids:
            marks = ",".join("?" * len(list_ids))
            rows = store.rows(conn.execute(
                f"SELECT * FROM contacts WHERE id IN (SELECT contact_id FROM list_members WHERE list_id IN ({marks}))", list_ids))
        else:
            rows = store.rows(conn.execute("SELECT * FROM contacts"))
    hours = config.settings()["min_hours_between_marketing"]
    eligible: list[dict[str, Any]] = []
    excluded = {"opted_out": 0, "no_consent": 0, "frequency_cap": 0}
    for c in rows:
        if not _matches(c, segment):
            continue
        decision = compliance.evaluate_template(c, {"status": "APPROVED"}, now, hours)
        if decision.allowed:
            eligible.append(c)
        else:
            excluded[decision.code] = excluded.get(decision.code, 0) + 1
    return {"eligible": eligible, "excluded": excluded}


def render_params(patterns: list[str], contact: dict[str, Any]) -> Optional[list[str]]:
    """Fill ``{name}``, ``{phone}``, ``{attr_key}`` placeholders (``{name|there}`` sets a fallback).
    None when a parameter ends up empty, since Meta rejects empty template parameters."""
    out: list[str] = []
    for pattern in patterns:
        def sub(m: re.Match) -> str:
            key, default = m.group(1), m.group(2) or ""
            value = {"name": contact["name"], "phone": contact["phone"]}.get(key)
            if value is None:
                value = contact["attrs"].get(key.removeprefix("attr."), "")
            return str(value).strip() or default
        text = _PLACEHOLDER.sub(sub, pattern).replace("\n", " ").strip()
        if not text:
            return None
        out.append(text)
    return out


# --- CRUD / lifecycle ------------------------------------------------------------

def get(campaign_id: int) -> Optional[dict[str, Any]]:
    with store.connect() as conn:
        return store.row_dict(conn.execute("SELECT * FROM campaigns WHERE id=?", (campaign_id,)).fetchone())


def list_campaigns() -> list[dict[str, Any]]:
    with store.connect() as conn:
        return store.rows(conn.execute("SELECT * FROM campaigns ORDER BY id DESC"))


def _validated(name: str, template_name: str, language: str, params: list[str]) -> dict[str, Any]:
    if not (name or "").strip():
        raise ValueError("campaign name required")
    tpl = templates.get(template_name, language)
    if tpl is None:
        raise ValueError(f"unknown template {template_name}/{language}; sync or create it first")
    if len(params) != templates.body_variable_count(tpl):
        raise ValueError(f"template needs {templates.body_variable_count(tpl)} body parameter(s), got {len(params)}")
    return tpl


def create(name: str, template_name: str, language: str, list_id: Optional[int] = None,
           segment: Optional[dict] = None, params: Optional[list[str]] = None) -> dict[str, Any]:
    params = [str(p) for p in (params or [])]
    _validated(name, template_name, language, params)
    ts = store.now()
    with store.connect() as conn:
        cur = conn.execute(
            "INSERT INTO campaigns (name, template_name, language, list_id, segment, params, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (name.strip(), template_name, language, list_id, json.dumps(segment or {}), json.dumps(params), ts, ts))
        return store.row_dict(conn.execute("SELECT * FROM campaigns WHERE id=?", (cur.lastrowid,)).fetchone())  # type: ignore[return-value]


def update(campaign_id: int, **fields: Any) -> dict[str, Any]:
    c = get(campaign_id)
    if c is None:
        raise ValueError("unknown campaign")
    if c["status"] != "draft":
        raise ValueError("only draft campaigns can be edited")
    merged = {**c, **{k: v for k, v in fields.items() if k in ("name", "template_name", "language", "list_id", "segment", "params")}}
    _validated(merged["name"], merged["template_name"], merged["language"], merged["params"])
    with store.connect() as conn:
        conn.execute("UPDATE campaigns SET name=?, template_name=?, language=?, list_id=?, segment=?, params=?, updated_at=? WHERE id=?",
                     (merged["name"], merged["template_name"], merged["language"], merged["list_id"],
                      json.dumps(merged["segment"]), json.dumps(merged["params"]), store.now(), campaign_id))
    return get(campaign_id)  # type: ignore[return-value]


def preview(campaign_id: int) -> dict[str, Any]:
    c = get(campaign_id)
    if c is None:
        raise ValueError("unknown campaign")
    return preview_spec(c["template_name"], c["language"], c["list_id"], c["segment"], c["params"])


def preview_spec(template_name: str, language: str, list_id: Optional[int], segment: dict, params: list[str]) -> dict[str, Any]:
    aud = audience(segment, list_id)
    cfg = config.settings()
    tpl = templates.get(template_name, language)
    sample = []
    for contact in aud["eligible"][:5]:
        sample.append({"phone": contact["phone"], "name": contact["name"], "params": render_params(params, contact)})
    missing = sum(1 for c in aud["eligible"] if params and render_params(params, c) is None)
    n = len(aud["eligible"])
    return {"eligible": n, "excluded": aud["excluded"], "missing_params": missing, "sample": sample,
            "template_status": tpl["status"] if tpl else "MISSING",
            "estimated_seconds": round(n / max(1, int(cfg["rate_limit_per_second"]))),
            "daily_cap": cfg["daily_cap"], "exceeds_daily_cap": n > int(cfg["daily_cap"])}


def _set_status(campaign_id: int, allowed_from: tuple[str, ...], to: str, **extra: Any) -> dict[str, Any]:
    c = get(campaign_id)
    if c is None:
        raise ValueError("unknown campaign")
    if c["status"] not in allowed_from:
        raise ValueError(f"campaign is {c['status']}; cannot move to {to}")
    sets = ["status=?", "updated_at=?"] + [f"{k}=?" for k in extra]
    with store.connect() as conn:
        conn.execute(f"UPDATE campaigns SET {', '.join(sets)} WHERE id=?", [to, store.now(), *extra.values(), campaign_id])
    return get(campaign_id)  # type: ignore[return-value]


def schedule(campaign_id: int, at: Optional[float] = None) -> dict[str, Any]:
    """Queue a draft to start at ``at`` (epoch seconds; now when omitted). Re-checks the template
    and audience so a campaign that could not send is rejected up front."""
    c = get(campaign_id)
    if c is None:
        raise ValueError("unknown campaign")
    tpl = templates.get(c["template_name"], c["language"])
    if tpl is None or tpl["status"] != "APPROVED":
        raise ValueError("template is not APPROVED by Meta yet; check its status")
    if not audience(c["segment"], c["list_id"])["eligible"]:
        raise ValueError("no opted-in contacts match this audience")
    return _set_status(campaign_id, ("draft", "paused"), "scheduled", scheduled_at=at or store.now())


def pause(campaign_id: int) -> dict[str, Any]:
    return _set_status(campaign_id, ("scheduled", "running"), "paused")


def resume(campaign_id: int) -> dict[str, Any]:
    c = get(campaign_id)
    if c and c["status"] == "paused":
        return _set_status(campaign_id, ("paused",), "running" if c["started_at"] else "scheduled",
                           **({} if c["started_at"] else {"scheduled_at": store.now()}))
    raise ValueError("only paused campaigns can resume")


def cancel(campaign_id: int) -> dict[str, Any]:
    out = _set_status(campaign_id, ("draft", "scheduled", "running", "paused"), "cancelled", finished_at=store.now())
    with store.connect() as conn:
        conn.execute("UPDATE campaign_messages SET status='skipped', error_code='cancelled' "
                     "WHERE campaign_id=? AND status IN ('queued','sending')", (campaign_id,))
    return out


def delete(campaign_id: int) -> None:
    c = get(campaign_id)
    if c and c["status"] in ("scheduled", "running"):
        raise ValueError("pause or cancel the campaign first")
    with store.connect() as conn:
        conn.execute("DELETE FROM campaigns WHERE id=?", (campaign_id,))


# --- sending ---------------------------------------------------------------------

def in_quiet_hours(now: Optional[float] = None, cfg: Optional[dict] = None) -> bool:
    q = (cfg or config.settings())["quiet_hours"] or {}
    if not (q.get("start") and q.get("end")):
        return False
    try:
        tz = ZoneInfo(q.get("timezone") or "UTC")
        local = datetime.fromtimestamp(store.now() if now is None else now, tz)
        start_h, start_m = (int(x) for x in str(q["start"]).split(":"))
        end_h, end_m = (int(x) for x in str(q["end"]).split(":"))
    except (ValueError, KeyError):
        return False  # a malformed window must not silently halt every campaign
    minutes, start, end = local.hour * 60 + local.minute, start_h * 60 + start_m, end_h * 60 + end_m
    return start <= minutes < end if start < end else (minutes >= start or minutes < end)


def sent_last_24h(conn, now: float) -> int:
    return conn.execute("SELECT COUNT(*) FROM campaign_messages WHERE sent_at > ?", (now - 86400,)).fetchone()[0]


def _materialize(campaign: dict[str, Any], now: float) -> int:
    aud = audience(campaign["segment"], campaign["list_id"], now)
    with store.connect() as conn:
        conn.executemany("INSERT OR IGNORE INTO campaign_messages (campaign_id, contact_id, phone) VALUES (?,?,?)",
                         [(campaign["id"], c["id"], c["phone"]) for c in aud["eligible"]])
        conn.execute("UPDATE campaigns SET status='running', started_at=?, updated_at=? WHERE id=?",
                     (now, now, campaign["id"]))
    return len(aud["eligible"])


def _acquire_lease(now: float, ttl: float) -> bool:
    with store.connect() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key=?", (TICK_LEASE_KEY,)).fetchone()
        if row and float(row["value"]) > now:
            return False
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?,?)", (TICK_LEASE_KEY, str(now + ttl)))
        # A row left 'sending' by a crashed run has an unknown outcome: never retry it (could double-send).
        conn.execute("UPDATE campaign_messages SET status='failed', error_code='interrupted', "
                     "error='send outcome unknown after interruption' WHERE status='sending'")
    return True


def _release_lease() -> None:
    with store.connect() as conn:
        conn.execute("DELETE FROM meta WHERE key=?", (TICK_LEASE_KEY,))


def _send_one(client: graph.GraphClient, campaign: dict[str, Any], tpl: dict[str, Any], msg: dict[str, Any], now: float) -> str:
    """Send one queued message. Returns 'sent', 'skipped', 'failed' or 'stop' (retryable outage)."""
    contact = contacts.get_contact(msg["contact_id"])
    with store.connect() as conn:  # claim first, so a parallel runner can never double-send
        claimed = conn.execute("UPDATE campaign_messages SET status='sending' WHERE id=? AND status='queued'", (msg["id"],)).rowcount
    if not claimed:
        return "skipped"
    try:
        params = render_params(campaign["params"], contact) if contact else None
        if campaign["params"] and params is None:
            raise compliance.SendBlocked(compliance.Decision(False, "missing_param", "a template parameter is empty for this contact"))
        auth = compliance.authorize_template(contact, tpl, now)  # fresh consent re-check from the DB
        wamid = client.send_template(auth, msg["phone"], tpl["name"], tpl["language"],
                                     templates.build_send_components(tpl, params or []))
    except compliance.SendBlocked as blocked:
        _finish(msg["id"], "skipped", code=blocked.code, error=str(blocked))
        return "skipped"
    except graph.GraphError as exc:
        if exc.retryable:
            _finish(msg["id"], "queued")  # released for the next tick
            return "stop"
        _finish(msg["id"], "failed", code=exc.code or str(exc.status), error=str(exc))
        return "failed"
    with store.connect() as conn:
        conn.execute("UPDATE campaign_messages SET status='sent', wamid=?, sent_at=? WHERE id=?", (wamid, now, msg["id"]))
        conn.execute("UPDATE contacts SET last_marketing_at=? WHERE id=?", (now, msg["contact_id"]))
    return "sent"


def _finish(message_id: int, status: str, code: str = "", error: str = "") -> None:
    with store.connect() as conn:
        conn.execute("UPDATE campaign_messages SET status=?, error_code=?, error=? WHERE id=?", (status, code, error, message_id))


def tick(now: Optional[float] = None, client: Optional[graph.GraphClient] = None, max_seconds: float = 45.0) -> dict[str, Any]:
    """Advance every due campaign, sending at the configured pace until ``max_seconds`` elapse, the
    daily cap is reached, or nothing is queued. Safe to call from several places: a lease allows
    one runner at a time."""
    cfg = config.settings()
    started = time.monotonic()
    now = store.now() if now is None else now
    report: dict[str, Any] = {"sent": 0, "skipped": 0, "failed": 0, "stopped": "", "campaigns": []}
    if in_quiet_hours(now, cfg):
        report["stopped"] = "quiet_hours"
        return report
    if not _acquire_lease(now, max_seconds + 30):
        report["stopped"] = "another_tick_running"
        return report
    try:
        client = client or graph.GraphClient(settings=cfg)
        interval = 1.0 / max(1, int(cfg["rate_limit_per_second"]))
        with store.connect() as conn:
            due = store.rows(conn.execute("SELECT * FROM campaigns WHERE status='scheduled' AND scheduled_at<=?", (now,)))
        for c in due:
            _materialize(c, now)
        with store.connect() as conn:
            running = store.rows(conn.execute("SELECT * FROM campaigns WHERE status='running' ORDER BY id"))
        for c in running:
            tpl = templates.get(c["template_name"], c["language"])
            if tpl is None or tpl["status"] != "APPROVED":
                _set_status(c["id"], ("running",), "paused")
                report["stopped"] = "template_not_approved"
                continue
            report["campaigns"].append(c["id"])
            while time.monotonic() - started < max_seconds and not report["stopped"]:
                with store.connect() as conn:
                    if sent_last_24h(conn, now) >= int(cfg["daily_cap"]):
                        report["stopped"] = "daily_cap"
                        break
                    msg = store.row_dict(conn.execute(
                        "SELECT * FROM campaign_messages WHERE campaign_id=? AND status='queued' ORDER BY id LIMIT 1", (c["id"],)).fetchone())
                    live = conn.execute("SELECT status FROM campaigns WHERE id=?", (c["id"],)).fetchone()["status"]
                if live != "running":
                    break
                if msg is None:
                    _set_status(c["id"], ("running",), "completed", finished_at=now)
                    break
                outcome = _send_one(client, c, tpl, msg, now)
                if outcome == "stop":
                    report["stopped"] = "api_unavailable"
                    break
                report[outcome if outcome in ("sent", "skipped", "failed") else "skipped"] += 1
                if outcome == "sent":
                    _sleep(interval)
    finally:
        _release_lease()
    return report
