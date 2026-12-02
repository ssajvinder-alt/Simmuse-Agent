"""Inbound webhook handling: delivery receipts, replies, opt-out / re-subscribe, template status.

Called by the WhatsApp Cloud adapter (which owns the signed webhook endpoint) for every ``changes``
entry. Opt-outs are honoured immediately and are never undone by anything but the contact's own
START message.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Optional

from plugins.whatsapp_marketing import config, contacts, inbox, store, templates

logger = logging.getLogger(__name__)

# Meta error: the recipient chose to stop receiving marketing messages from this business.
USER_OPTED_OUT_CODES = {"131050"}
_RANK = {"queued": 0, "sending": 0, "sent": 1, "delivered": 2, "read": 3}
_NORMALIZE = re.compile(r"[^\w\s]", re.UNICODE)
REPLY_ATTRIBUTION_WINDOW = 7 * 86400


def _normalized(text: str) -> str:
    return " ".join(_NORMALIZE.sub(" ", (text or "").lower()).split())


def classify(text: str, payload: str, cfg: dict[str, Any]) -> str:
    """'opt_out', 'opt_in' or '' for an inbound text / button payload."""
    if payload and payload == cfg["opt_out_button_payload"]:
        return "opt_out"
    norm = _normalized(text)
    if norm in {_normalized(k) for k in cfg["opt_out_keywords"]}:
        return "opt_out"
    if norm in {_normalized(k) for k in cfg["opt_in_keywords"]}:
        return "opt_in"
    return ""


def _configured_number_matches(value: dict[str, Any]) -> bool:
    mine = config.credentials()["phone_number_id"]
    theirs = str((value.get("metadata") or {}).get("phone_number_id") or "")
    return not (mine and theirs and mine != theirs)


def handle_change(change: dict[str, Any], entry: Optional[dict[str, Any]] = None) -> set[str]:
    """Process one webhook ``change``; returns the wamids the agent must NOT also process."""
    field, value = change.get("field"), change.get("value") or {}
    if not isinstance(value, dict):
        return set()
    if field == "message_template_status_update":
        waba = config.credentials()["waba_id"]
        if not waba or str((entry or {}).get("id") or "") == waba:
            templates.apply_status_update(value)
        return set()
    if field != "messages" or not _configured_number_matches(value):
        return set()
    for status in value.get("statuses") or []:
        if isinstance(status, dict):
            _apply_status(status)
    claimed: set[str] = set()
    names = {str(c.get("wa_id")): str((c.get("profile") or {}).get("name") or "")
             for c in value.get("contacts") or [] if isinstance(c, dict)}
    for message in value.get("messages") or []:
        if isinstance(message, dict) and _apply_inbound(message, names):
            claimed.add(str(message.get("id") or ""))
    claimed.discard("")
    return claimed


def _apply_status(status: dict[str, Any]) -> None:
    wamid, state = str(status.get("id") or ""), str(status.get("status") or "")
    if not wamid or state not in ("sent", "delivered", "read", "failed"):
        return
    try:
        at = float(status.get("timestamp") or store.now())
    except (TypeError, ValueError):
        at = store.now()
    opted_out_phone = ""
    with store.connect() as conn:
        row = conn.execute("SELECT id, contact_id, status FROM campaign_messages WHERE wamid=?", (wamid,)).fetchone()
        if row is None:
            return
        if state == "failed":
            err = (status.get("errors") or [{}])[0]
            code = str(err.get("code") or "")
            if row["status"] in ("queued", "sending", "sent"):
                conn.execute("UPDATE campaign_messages SET status='failed', error_code=?, error=? WHERE id=?",
                             (code, str(err.get("title") or err.get("message") or "failed")[:300], row["id"]))
            if code in USER_OPTED_OUT_CODES:
                opted_out_phone = conn.execute("SELECT phone FROM contacts WHERE id=?", (row["contact_id"],)).fetchone()["phone"]
        else:
            if _RANK.get(row["status"], 0) < _RANK[state]:
                conn.execute("UPDATE campaign_messages SET status=? WHERE id=?", (state, row["id"]))
            col = {"sent": "sent_at", "delivered": "delivered_at", "read": "read_at"}[state]
            conn.execute(f"UPDATE campaign_messages SET {col}=COALESCE({col}, ?) WHERE id=?", (at, row["id"]))
            if state == "read":
                conn.execute("UPDATE campaign_messages SET delivered_at=COALESCE(delivered_at, ?) WHERE id=?", (at, row["id"]))
    if opted_out_phone:
        contacts.record_opt_out(opted_out_phone, "meta_marketing_stop", f"Meta error 131050 on {wamid}")


def _message_text(message: dict[str, Any]) -> tuple[str, str, str]:
    """(kind, text, button payload) of an inbound message."""
    kind = str(message.get("type") or "text")
    if kind == "text":
        return kind, str((message.get("text") or {}).get("body") or ""), ""
    if kind == "button":
        btn = message.get("button") or {}
        return kind, str(btn.get("text") or ""), str(btn.get("payload") or "")
    if kind == "interactive":
        inner = (message.get("interactive") or {}).get("button_reply") or (message.get("interactive") or {}).get("list_reply") or {}
        return kind, str(inner.get("title") or ""), str(inner.get("id") or "")
    return kind, f"[{kind}]", ""


def _apply_inbound(message: dict[str, Any], names: dict[str, str]) -> bool:
    """Store the message and act on opt-out / re-subscribe. True when the agent must not see it."""
    phone = contacts.normalize_phone(message.get("from"), "")
    if not phone:
        return False
    kind, text, payload = _message_text(message)
    cfg = config.settings()
    action = classify(text, payload, cfg)
    wamid = str(message.get("id") or "")
    try:
        at = float(message.get("timestamp") or store.now())
    except (TypeError, ValueError):
        at = store.now()
    known = contacts.get_contact_by_phone(phone)
    was_marketing_contact = bool(known and known["consent_status"] != "none") or _has_campaign_history(phone)
    campaign_id = None if action else _attribute_reply(phone, at)
    inbox.record_inbound(phone, wamid, kind, text or f"[{kind}]", at, campaign_id, names.get(phone, ""))
    if action == "opt_out":
        contacts.record_opt_out(phone, "inbound_keyword" if not payload else "opt_out_button", f"message {wamid}: {text or payload}", at)
        _confirm_opt_out(phone, cfg)
        return was_marketing_contact
    if action == "opt_in" and known and known["consent_status"] == "opted_out":
        contacts.record_opt_in(phone, "inbound_keyword", f"message {wamid}: {text}", at)
        return True
    return False


def _has_campaign_history(phone: str) -> bool:
    with store.connect() as conn:
        return conn.execute("SELECT 1 FROM campaign_messages WHERE phone=? LIMIT 1", (phone,)).fetchone() is not None


def _attribute_reply(phone: str, at: float) -> Optional[int]:
    """Mark the contact's latest recent campaign message as replied; returns its campaign id.
    Meta timestamps are whole seconds, so allow one second of rounding against ``sent_at``."""
    with store.connect() as conn:
        row = conn.execute(
            "SELECT id, campaign_id FROM campaign_messages WHERE phone=? AND sent_at IS NOT NULL AND sent_at<=? AND sent_at>=? "
            "ORDER BY sent_at DESC LIMIT 1", (phone, at + 1, at - REPLY_ATTRIBUTION_WINDOW)).fetchone()
        if row is None:
            return None
        conn.execute("UPDATE campaign_messages SET replied_at=COALESCE(replied_at, ?) WHERE id=?", (at, row["id"]))
        return int(row["campaign_id"])


def _confirm_opt_out(phone: str, cfg: dict[str, Any]) -> None:
    """One confirmation, inside the 24h window the opt-out message just opened."""
    text = (cfg.get("opt_out_confirmation") or "").strip()
    if not text or not config.is_configured():
        return
    try:
        inbox.reply(phone, text)
    except Exception as exc:  # health: allow BLE001 -- a failed courtesy message must never block the opt-out
        logger.warning("whatsapp-marketing: opt-out confirmation not sent: %s", exc.__class__.__name__)


def observer(change: dict[str, Any], entry: Optional[dict[str, Any]] = None) -> set[str]:
    """Adapter-facing entry point: never raises, so a bug here cannot drop an agent message."""
    try:
        return handle_change(change, entry)
    except Exception:  # health: allow BLE001 -- observer isolation: marketing bookkeeping must not break chat ingress
        logger.exception("whatsapp-marketing webhook handling failed")
        return set()

