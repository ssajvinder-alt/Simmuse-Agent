"""Contacts, lists and the consent ledger.

Consent is explicit and recorded: a contact is messageable only when ``consent_status`` is
``opted_in`` (set by :func:`record_opt_in` with a non-empty source). Opt-out is sticky: CSV imports
and bulk edits can never undo it; only the contact's own START keyword or an explicit, evidenced
``reconsent`` can.
"""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any, Iterable, Optional

from plugins.whatsapp_marketing import config, store

CONSENT_STATUSES = ("none", "opted_in", "opted_out")
MAX_SOURCE_LEN = 64


class ConsentError(ValueError):
    """A consent change that would violate the consent rules."""


def normalize_phone(raw: Any, default_country_code: Optional[str] = None) -> Optional[str]:
    """Digits-only E.164 (no ``+``), or None when it cannot be a valid number. A national-format
    number gets ``default_country_code`` prepended only when it is a 10-digit number."""
    text = str(raw or "").strip()
    if not text:
        return None
    has_plus = text.startswith("+") or text.startswith("00")
    digits = re.sub(r"\D", "", text)
    if text.startswith("00"):
        digits = digits[2:]
    cc = re.sub(r"\D", "", default_country_code if default_country_code is not None
                else config.settings()["default_country_code"] or "")
    if not has_plus and cc and len(digits) == 10:
        digits = cc + digits
    if not (8 <= len(digits) <= 15) or digits.startswith("0"):
        return None
    return digits


def _clean_tags(tags: Iterable[Any] | str | None) -> list[str]:
    if isinstance(tags, str):
        tags = re.split(r"[;,|]", tags)
    out: list[str] = []
    for tag in tags or []:
        t = str(tag).strip().lower()
        if t and t not in out:
            out.append(t[:48])
    return out


def _ledger(conn: sqlite3.Connection, contact_id: int, event: str, source: str, evidence: str, at: float) -> None:
    conn.execute("INSERT INTO consent_events (contact_id, event, source, evidence, at) VALUES (?,?,?,?,?)",
                 (contact_id, event, source, evidence, at))
    status = "opted_in" if event == "opt_in" else "opted_out"
    conn.execute("UPDATE contacts SET consent_status=?, consent_at=?, consent_source=?, updated_at=? WHERE id=?",
                 (status, at, source, store.now(), contact_id))


def upsert_contact(conn: sqlite3.Connection, phone: str, name: str = "", tags: Any = None,
                   attrs: Optional[dict] = None) -> tuple[int, bool]:
    """Insert or merge a contact; returns ``(id, created)``. Never touches consent."""
    ts = store.now()
    row = conn.execute("SELECT id, name, tags, attrs FROM contacts WHERE phone=?", (phone,)).fetchone()
    new_tags = _clean_tags(tags)
    if row is None:
        cur = conn.execute(
            "INSERT INTO contacts (phone, name, tags, attrs, created_at, updated_at) VALUES (?,?,?,?,?,?)",
            (phone, (name or "").strip(), json.dumps(new_tags), json.dumps(attrs or {}), ts, ts))
        return int(cur.lastrowid), True
    merged_tags = _clean_tags(json.loads(row["tags"] or "[]") + new_tags)
    merged_attrs = {**json.loads(row["attrs"] or "{}"), **(attrs or {})}
    conn.execute("UPDATE contacts SET name=?, tags=?, attrs=?, updated_at=? WHERE id=?",
                 ((name or row["name"]).strip(), json.dumps(merged_tags), json.dumps(merged_attrs), ts, row["id"]))
    return int(row["id"]), False


def _apply_opt_in(conn: sqlite3.Connection, contact_id: int, source: str, evidence: str, at: float,
                  reconsent: bool) -> None:
    source = (source or "").strip()[:MAX_SOURCE_LEN]
    if not source:
        raise ConsentError("an opt-in needs a source (how and where the person agreed)")
    row = conn.execute("SELECT consent_status FROM contacts WHERE id=?", (contact_id,)).fetchone()
    if row is None:
        raise ConsentError("unknown contact")
    if row["consent_status"] == "opted_out" and source != "inbound_keyword":
        if not (reconsent and (evidence or "").strip()):
            raise ConsentError("contact opted out; re-opt-in needs the contact's own START message or "
                               "reconsent=True with evidence of their new agreement")
    _ledger(conn, contact_id, "opt_in", source, (evidence or "").strip(), at)


def record_opt_in(phone: str, source: str, evidence: str = "", at: Optional[float] = None,
                  reconsent: bool = False, name: str = "") -> dict[str, Any]:
    normalized = normalize_phone(phone)
    if not normalized:
        raise ConsentError(f"invalid phone number: {phone!r}")
    with store.connect() as conn:
        contact_id, _ = upsert_contact(conn, normalized, name=name)
        _apply_opt_in(conn, contact_id, source, evidence, at or store.now(), reconsent)
        return store.row_dict(conn.execute("SELECT * FROM contacts WHERE id=?", (contact_id,)).fetchone())  # type: ignore[return-value]


def record_opt_out(phone: str, source: str, evidence: str = "", at: Optional[float] = None) -> Optional[dict[str, Any]]:
    """Opt a contact out. An unknown number is recorded too, so a later import cannot resurrect it."""
    normalized = normalize_phone(phone)
    if not normalized:
        return None
    with store.connect() as conn:
        contact_id, _ = upsert_contact(conn, normalized)
        _ledger(conn, contact_id, "opt_out", (source or "manual").strip()[:MAX_SOURCE_LEN],
                (evidence or "").strip(), at or store.now())
        return store.row_dict(conn.execute("SELECT * FROM contacts WHERE id=?", (contact_id,)).fetchone())


def get_contact(contact_id: int) -> Optional[dict[str, Any]]:
    with store.connect() as conn:
        return store.row_dict(conn.execute("SELECT * FROM contacts WHERE id=?", (contact_id,)).fetchone())


def get_contact_by_phone(phone: str) -> Optional[dict[str, Any]]:
    normalized = normalize_phone(phone)
    if not normalized:
        return None
    with store.connect() as conn:
        return store.row_dict(conn.execute("SELECT * FROM contacts WHERE phone=?", (normalized,)).fetchone())


def consent_history(contact_id: int) -> list[dict[str, Any]]:
    with store.connect() as conn:
        return store.rows(conn.execute("SELECT * FROM consent_events WHERE contact_id=? ORDER BY id", (contact_id,)))


def _filters(search: str, consent: str, tag: str, list_id: Optional[int]) -> tuple[str, list[Any]]:
    where, args = ["1=1"], []  # type: list[str], list[Any]
    if search:
        where.append("(phone LIKE ? OR name LIKE ?)")
        args += [f"%{search}%", f"%{search}%"]
    if consent in CONSENT_STATUSES:
        where.append("consent_status=?")
        args.append(consent)
    if tag:
        where.append("EXISTS (SELECT 1 FROM json_each(contacts.tags) WHERE value=?)")
        args.append(tag.strip().lower())
    if list_id:
        where.append("id IN (SELECT contact_id FROM list_members WHERE list_id=?)")
        args.append(int(list_id))
    return " AND ".join(where), args


def list_contacts(search: str = "", consent: str = "", tag: str = "", list_id: Optional[int] = None,
                  limit: int = 100, offset: int = 0) -> dict[str, Any]:
    where, args = _filters(search, consent, tag, list_id)
    with store.connect() as conn:
        total = conn.execute(f"SELECT COUNT(*) FROM contacts WHERE {where}", args).fetchone()[0]
        items = store.rows(conn.execute(
            f"SELECT * FROM contacts WHERE {where} ORDER BY id DESC LIMIT ? OFFSET ?",
            [*args, max(1, min(int(limit), 500)), max(0, int(offset))]))
    return {"total": total, "items": items}


def summary() -> dict[str, int]:
    with store.connect() as conn:
        counts = {s: 0 for s in CONSENT_STATUSES}
        for row in conn.execute("SELECT consent_status, COUNT(*) AS n FROM contacts GROUP BY consent_status"):
            counts[row["consent_status"]] = row["n"]
    counts["total"] = sum(counts.values())
    return counts


def set_tags(contact_id: int, tags: Iterable[str]) -> None:
    with store.connect() as conn:
        conn.execute("UPDATE contacts SET tags=?, updated_at=? WHERE id=?",
                     (json.dumps(_clean_tags(tags)), store.now(), contact_id))


def delete_contact(contact_id: int) -> None:
    """Erase a contact and its history (data-subject deletion). The phone is kept out of future
    sends only if the person opted out first: record that before deleting when it matters."""
    with store.connect() as conn:
        conn.execute("DELETE FROM contacts WHERE id=?", (contact_id,))


# --- lists ------------------------------------------------------------------

def create_list(name: str) -> dict[str, Any]:
    name = (name or "").strip()
    if not name:
        raise ValueError("list name required")
    with store.connect() as conn:
        conn.execute("INSERT OR IGNORE INTO lists (name, created_at) VALUES (?,?)", (name, store.now()))
        return store.row_dict(conn.execute("SELECT * FROM lists WHERE name=?", (name,)).fetchone())  # type: ignore[return-value]


def get_lists() -> list[dict[str, Any]]:
    with store.connect() as conn:
        return store.rows(conn.execute(
            "SELECT l.*, COUNT(c.id) AS members, "
            "COALESCE(SUM(c.consent_status='opted_in'),0) AS opted_in "
            "FROM lists l LEFT JOIN list_members m ON m.list_id=l.id "
            "LEFT JOIN contacts c ON c.id=m.contact_id GROUP BY l.id ORDER BY l.name"))


def add_to_list(list_id: int, contact_ids: Iterable[int]) -> int:
    with store.connect() as conn:
        before = conn.total_changes
        conn.executemany("INSERT OR IGNORE INTO list_members (list_id, contact_id) VALUES (?,?)",
                         [(int(list_id), int(c)) for c in contact_ids])
        return conn.total_changes - before


def remove_from_list(list_id: int, contact_ids: Iterable[int]) -> None:
    with store.connect() as conn:
        conn.executemany("DELETE FROM list_members WHERE list_id=? AND contact_id=?",
                         [(int(list_id), int(c)) for c in contact_ids])


def delete_list(list_id: int) -> None:
    with store.connect() as conn:
        conn.execute("DELETE FROM lists WHERE id=?", (int(list_id),))
