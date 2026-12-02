"""Reply inbox: inbound WhatsApp messages and free-form replies inside the 24-hour window."""

from __future__ import annotations

from typing import Any, Optional

from plugins.whatsapp_marketing import compliance, contacts, graph, store


def threads(limit: int = 100) -> list[dict[str, Any]]:
    with store.connect() as conn:
        out = store.rows(conn.execute(
            "SELECT i.phone, MAX(i.at) AS last_at, SUM(i.direction='in' AND i.is_read=0) AS unread, "
            "(SELECT body FROM inbox j WHERE j.phone=i.phone ORDER BY j.at DESC, j.id DESC LIMIT 1) AS last_body, "
            "c.id AS contact_id, c.name, c.consent_status, c.last_inbound_at "
            "FROM inbox i LEFT JOIN contacts c ON c.phone=i.phone GROUP BY i.phone ORDER BY last_at DESC LIMIT ?",
            (max(1, min(int(limit), 500)),)))
    now = store.now()
    for t in out:
        t["window_open"] = compliance.evaluate_session({"last_inbound_at": t["last_inbound_at"]}, now).allowed
    return out


def thread(phone: str, limit: int = 200) -> list[dict[str, Any]]:
    with store.connect() as conn:
        rows = store.rows(conn.execute(
            "SELECT * FROM (SELECT * FROM inbox WHERE phone=? ORDER BY at DESC, id DESC LIMIT ?) ORDER BY at, id",
            (phone, max(1, min(int(limit), 500)))))
    return rows


def mark_read(phone: str) -> None:
    with store.connect() as conn:
        conn.execute("UPDATE inbox SET is_read=1 WHERE phone=? AND direction='in'", (phone,))


def record_inbound(phone: str, wamid: str, kind: str, body: str, at: float, campaign_id: Optional[int] = None,
                   name: str = "") -> bool:
    """Store an inbound message (False when the wamid was already stored: Meta redelivers). A new
    sender becomes a contact with NO consent; the message only opens the 24-hour reply window."""
    with store.connect() as conn:
        contact_id, _ = contacts.upsert_contact(conn, phone, name)
        row = {"id": contact_id}
        cur = conn.execute(
            "INSERT OR IGNORE INTO inbox (contact_id, phone, direction, wamid, kind, body, at, campaign_id) "
            "VALUES (?,?,'in',?,?,?,?,?)", (contact_id, phone, wamid or None, kind, body, at, campaign_id))
        if cur.rowcount:
            conn.execute("UPDATE contacts SET last_inbound_at=MAX(COALESCE(last_inbound_at,0), ?) WHERE id=?", (at, contact_id))
        return bool(cur.rowcount)


def reply(phone: str, text: str, client: Optional[graph.GraphClient] = None) -> dict[str, Any]:
    """Send a free-form reply. Allowed only inside the 24-hour window the contact opened by
    messaging first; outside it :class:`compliance.SendBlocked` is raised."""
    text = (text or "").strip()
    if not text:
        raise ValueError("reply text required")
    contact = contacts.get_contact_by_phone(phone)
    auth = compliance.authorize_session(contact)
    wamid = (client or graph.GraphClient()).send_text(auth, contact["phone"], text)  # type: ignore[index]
    with store.connect() as conn:
        conn.execute("INSERT OR IGNORE INTO inbox (contact_id, phone, direction, wamid, kind, body, at, is_read) "
                     "VALUES (?,?,'out',?,'text',?,?,1)", (contact["id"], contact["phone"], wamid or None, text, store.now()))  # type: ignore[index]
    return {"wamid": wamid}
