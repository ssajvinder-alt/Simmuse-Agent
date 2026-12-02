"""Message template management: local drafts, submission to Meta, approval-status sync.

Only templates Meta has APPROVED can be sent. Marketing templates always carry a one-tap
``Stop promotions`` quick-reply button so every marketing message offers an opt-out.
"""

from __future__ import annotations

import json
import re
from typing import Any, Optional

from plugins.whatsapp_marketing import config, graph, store

CATEGORIES = ("MARKETING", "UTILITY", "AUTHENTICATION")
STATUSES = ("DRAFT", "PENDING", "APPROVED", "REJECTED", "PAUSED", "DISABLED", "IN_APPEAL", "FLAGGED")
OPT_OUT_BUTTON_TEXT = "Stop promotions"
_NAME_RE = re.compile(r"^[a-z0-9_]{1,512}$")
_LANG_RE = re.compile(r"^[a-z]{2,3}(_[A-Z]{2})?$")
_VAR_RE = re.compile(r"\{\{(\d+)\}\}")
_OPT_OUT_TEXT_RE = re.compile(r"\b(stop|unsubscribe|opt[ -]?out)\b", re.IGNORECASE)


def _variables(text: str) -> list[int]:
    return [int(n) for n in _VAR_RE.findall(text or "")]


def build_components(body: str, header: str = "", footer: str = "", buttons: Optional[list[dict]] = None,
                     example_values: Optional[list[str]] = None, category: str = "MARKETING") -> list[dict]:
    """Assemble Cloud API components. A MARKETING template without an opt-out quick reply gets one."""
    components: list[dict[str, Any]] = []
    if header.strip():
        comp: dict[str, Any] = {"type": "HEADER", "format": "TEXT", "text": header.strip()}
        if _variables(header):
            comp["example"] = {"header_text": [(example_values or ["Example"])[0]]}
        components.append(comp)
    body_comp: dict[str, Any] = {"type": "BODY", "text": body.strip()}
    n_vars = len(set(_variables(body)))
    if n_vars:
        body_comp["example"] = {"body_text": [list(example_values or [])[:n_vars]]}
    components.append(body_comp)
    if footer.strip():
        components.append({"type": "FOOTER", "text": footer.strip()})
    btns = [dict(b) for b in (buttons or [])]
    if category == "MARKETING" and not any(
            b.get("type") == "QUICK_REPLY" and _OPT_OUT_TEXT_RE.search(b.get("text", "")) for b in btns):
        btns.append({"type": "QUICK_REPLY", "text": OPT_OUT_BUTTON_TEXT})
    if btns:
        components.append({"type": "BUTTONS", "buttons": btns})
    return components


def validate(name: str, language: str, category: str, components: list[dict]) -> list[str]:
    errors: list[str] = []
    if not _NAME_RE.match(name or ""):
        errors.append("name must be lowercase letters, digits and underscores only")
    if not _LANG_RE.match(language or ""):
        errors.append("language must be a Meta language code such as en, en_US or hi")
    if category not in CATEGORIES:
        errors.append(f"category must be one of {', '.join(CATEGORIES)}")
    by_type = {c.get("type"): c for c in components}
    body = by_type.get("BODY")
    if not body or not (body.get("text") or "").strip():
        return errors + ["a BODY component with text is required"]
    text = body["text"]
    if len(text) > 1024:
        errors.append("body is longer than 1024 characters")
    nums = _variables(text)
    if nums and sorted(set(nums)) != list(range(1, len(set(nums)) + 1)):
        errors.append("body variables must be numbered {{1}}, {{2}}, ... without gaps")
    if nums and (text.lstrip().startswith("{{") or text.rstrip().endswith("}}")):
        errors.append("body cannot start or end with a variable")
    if nums and not ((body.get("example") or {}).get("body_text") or [[]])[0]:
        errors.append("body variables need example values")
    header = by_type.get("HEADER")
    if header and header.get("format") == "TEXT" and len(header.get("text", "")) > 60:
        errors.append("header is longer than 60 characters")
    footer = by_type.get("FOOTER")
    if footer and len(footer.get("text", "")) > 60:
        errors.append("footer is longer than 60 characters")
    buttons = (by_type.get("BUTTONS") or {}).get("buttons") or []
    if len(buttons) > 10:
        errors.append("a template allows at most 10 buttons")
    for b in buttons:
        if b.get("type") not in ("QUICK_REPLY", "URL", "PHONE_NUMBER"):
            errors.append(f"unsupported button type {b.get('type')!r}")
        if len(b.get("text", "")) > 25 or not b.get("text"):
            errors.append("button text is required and limited to 25 characters")
    if category == "MARKETING" and not any(
            b.get("type") == "QUICK_REPLY" and _OPT_OUT_TEXT_RE.search(b.get("text", "")) for b in buttons):
        errors.append("MARKETING templates need a quick-reply opt-out button (build_components adds one)")
    return errors


def save_draft(name: str, language: str, category: str, components: list[dict]) -> dict[str, Any]:
    errors = validate(name, language, category, components)
    if errors:
        raise ValueError("; ".join(errors))
    with store.connect() as conn:
        existing = conn.execute("SELECT status FROM templates WHERE name=? AND language=?", (name, language)).fetchone()
        if existing and existing["status"] not in ("DRAFT", "REJECTED"):
            raise ValueError(f"template {name}/{language} is {existing['status']}; Meta templates are not editable "
                             "once submitted. Create a new name or delete it first.")
        conn.execute(
            "INSERT INTO templates (name, language, category, components, status, updated_at) VALUES (?,?,?,?, 'DRAFT', ?) "
            "ON CONFLICT(name, language) DO UPDATE SET category=excluded.category, components=excluded.components, "
            "status='DRAFT', reason='', updated_at=excluded.updated_at",
            (name, language, category, json.dumps(components), store.now()))
        return store.row_dict(conn.execute("SELECT * FROM templates WHERE name=? AND language=?", (name, language)).fetchone())  # type: ignore[return-value]


def submit(name: str, language: str, client: Optional[graph.GraphClient] = None) -> dict[str, Any]:
    tpl = get(name, language)
    if tpl is None:
        raise ValueError("unknown template")
    if tpl["status"] not in ("DRAFT", "REJECTED"):
        raise ValueError(f"template is already {tpl['status']}")
    errors = validate(tpl["name"], tpl["language"], tpl["category"], tpl["components"])
    if errors:
        raise ValueError("; ".join(errors))
    client = client or graph.GraphClient()
    resp = client.create_template(tpl["name"], tpl["language"], tpl["category"], tpl["components"])
    with store.connect() as conn:
        conn.execute("UPDATE templates SET status=?, meta_id=?, reason='', updated_at=? WHERE name=? AND language=?",
                     (str(resp.get("status") or "PENDING").upper(), str(resp.get("id") or ""), store.now(), name, language))
    return get(name, language)  # type: ignore[return-value]


def sync(client: Optional[graph.GraphClient] = None) -> dict[str, int]:
    """Pull every template and its approval status from Meta into the local table."""
    remote = (client or graph.GraphClient()).list_templates()
    counts = {"synced": 0}
    with store.connect() as conn:
        for t in remote:
            conn.execute(
                "INSERT INTO templates (name, language, category, components, status, meta_id, reason, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(name, language) DO UPDATE SET category=excluded.category, "
                "components=excluded.components, status=excluded.status, meta_id=excluded.meta_id, "
                "reason=excluded.reason, updated_at=excluded.updated_at",
                (t.get("name"), t.get("language"), str(t.get("category") or "MARKETING").upper(),
                 json.dumps(t.get("components") or []), str(t.get("status") or "PENDING").upper(),
                 str(t.get("id") or ""), str(t.get("rejected_reason") or "").replace("NONE", ""), store.now()))
            counts["synced"] += 1
    return counts


def apply_status_update(value: dict[str, Any]) -> bool:
    """Handle a ``message_template_status_update`` webhook value."""
    name, lang = value.get("message_template_name"), value.get("message_template_language")
    event = str(value.get("event") or "").upper()
    if not (name and lang and event):
        return False
    status = {"APPROVED": "APPROVED", "REJECTED": "REJECTED", "PENDING": "PENDING", "PAUSED": "PAUSED",
              "DISABLED": "DISABLED", "IN_APPEAL": "IN_APPEAL", "FLAGGED": "FLAGGED"}.get(event)
    if status is None:
        return False
    reason = "" if str(value.get("reason") or "NONE") == "NONE" else str(value.get("reason"))
    with store.connect() as conn:
        cur = conn.execute("UPDATE templates SET status=?, reason=?, updated_at=? WHERE name=? AND language=?",
                           (status, reason, store.now(), name, lang))
        return cur.rowcount > 0


def get(name: str, language: Optional[str] = None) -> Optional[dict[str, Any]]:
    with store.connect() as conn:
        if language:
            return store.row_dict(conn.execute("SELECT * FROM templates WHERE name=? AND language=?", (name, language)).fetchone())
        return store.row_dict(conn.execute("SELECT * FROM templates WHERE name=? ORDER BY updated_at DESC", (name,)).fetchone())


def list_templates(status: str = "") -> list[dict[str, Any]]:
    with store.connect() as conn:
        if status:
            return store.rows(conn.execute("SELECT * FROM templates WHERE status=? ORDER BY name", (status.upper(),)))
        return store.rows(conn.execute("SELECT * FROM templates ORDER BY name, language"))


def delete(name: str, language: str, client: Optional[graph.GraphClient] = None) -> None:
    tpl = get(name, language)
    if tpl is None:
        return
    if tpl["status"] != "DRAFT":
        (client or graph.GraphClient()).delete_template(name)
    with store.connect() as conn:
        conn.execute("DELETE FROM templates WHERE name=? AND language=?", (name, language))


def body_variable_count(template: dict[str, Any]) -> int:
    for comp in template.get("components") or []:
        if comp.get("type") == "BODY":
            return len(set(_variables(comp.get("text", ""))))
    return 0


def build_send_components(template: dict[str, Any], body_params: list[str]) -> list[dict[str, Any]]:
    """Per-recipient ``components`` for a template send: body variables plus the payload of every
    quick-reply button (the opt-out button carries ``opt_out_button_payload`` so the tap is
    recognised as a one-tap opt-out)."""
    out: list[dict[str, Any]] = []
    if body_params:
        out.append({"type": "body", "parameters": [{"type": "text", "text": p} for p in body_params]})
    buttons = next((c.get("buttons") or [] for c in template.get("components") or [] if c.get("type") == "BUTTONS"), [])
    payload = config.settings()["opt_out_button_payload"]
    for index, b in enumerate(buttons):
        if b.get("type") == "QUICK_REPLY":
            token = payload if _OPT_OUT_TEXT_RE.search(b.get("text", "")) else f"reply:{b.get('text', '')[:40]}"
            out.append({"type": "button", "sub_type": "quick_reply", "index": str(index),
                        "parameters": [{"type": "payload", "payload": token}]})
    return out
