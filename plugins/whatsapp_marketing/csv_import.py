"""CSV contact import with consent capture.

Columns (case-insensitive): ``phone`` (aliases: mobile, whatsapp, number), ``name``, ``tags``
(comma/semicolon/pipe separated), ``opt_in`` (aliases: consent; yes/true/1), ``consent_source``,
``consent_date`` (ISO date), ``consent_evidence``. Every other column becomes a custom attribute
usable as a template variable.

A row is marked opted-in ONLY when its ``opt_in`` cell is truthy AND it names a consent source
(its own ``consent_source`` cell, or the import-level ``consent_source`` the operator attests to).
Everything else imports as a contact with no consent, which no send path will message.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Any, Optional

from plugins.whatsapp_marketing import contacts, store

MAX_ROWS = 50_000
_PHONE_COLS = ("phone", "mobile", "whatsapp", "number", "phone_number", "msisdn")
_CONSENT_COLS = ("opt_in", "optin", "consent")
_RESERVED = set(_PHONE_COLS) | set(_CONSENT_COLS) | {
    "name", "tags", "consent_source", "consent_date", "consent_evidence", "list"}
_TRUTHY = {"1", "true", "yes", "y", "opted_in", "opt-in", "optin", "agreed"}


def _parse_date(text: str) -> Optional[float]:
    text = (text or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp() if dt.timestamp() <= store.now() + 86400 else None


def _first(row: dict[str, str], names: tuple[str, ...]) -> str:
    return next((row[n].strip() for n in names if row.get(n, "").strip()), "")


def import_csv(text: str, consent_source: str = "", attest_consent: bool = False,
               tags: Any = None, list_name: str = "") -> dict[str, Any]:
    """Import ``text``. ``consent_source``+``attest_consent`` let the operator state that every row
    marked opt-in agreed through that channel (e.g. "website signup form 2026-01"); without the
    attestation a row needs its own ``consent_source``. Returns a per-row report."""
    reader = csv.DictReader(io.StringIO((text or "").lstrip("﻿")))
    if not reader.fieldnames:
        raise ValueError("CSV has no header row")
    reader.fieldnames = [str(f or "").strip().lower() for f in reader.fieldnames]
    if not any(c in reader.fieldnames for c in _PHONE_COLS):
        raise ValueError("CSV needs a phone column (phone, mobile, whatsapp or number)")
    default_source = (consent_source or "").strip() if attest_consent else ""
    report: dict[str, Any] = {"created": 0, "updated": 0, "opted_in": 0, "no_consent": 0, "blocked_opted_out": 0,
                              "invalid": [], "duplicates": 0, "total_rows": 0}
    seen: set[str] = set()
    list_id: Optional[int] = None
    with store.connect() as conn:
        if list_name.strip():
            conn.execute("INSERT OR IGNORE INTO lists (name, created_at) VALUES (?,?)", (list_name.strip(), store.now()))
            list_id = conn.execute("SELECT id FROM lists WHERE name=?", (list_name.strip(),)).fetchone()["id"]
        for line_no, raw in enumerate(reader, start=2):
            report["total_rows"] += 1
            if report["total_rows"] > MAX_ROWS:
                raise ValueError(f"CSV exceeds {MAX_ROWS} rows; split the file")
            row = {k: (v or "") for k, v in raw.items() if k}
            phone = contacts.normalize_phone(_first(row, _PHONE_COLS))
            if not phone:
                report["invalid"].append({"line": line_no, "value": _first(row, _PHONE_COLS), "reason": "invalid phone"})
                continue
            if phone in seen:
                report["duplicates"] += 1
                continue
            seen.add(phone)
            attrs = {k: v.strip() for k, v in row.items() if k not in _RESERVED and v.strip()}
            row_tags = contacts._clean_tags(row.get("tags", "")) + contacts._clean_tags(tags)
            contact_id, created = contacts.upsert_contact(conn, phone, row.get("name", ""), row_tags, attrs)
            report["created" if created else "updated"] += 1
            if list_id:
                conn.execute("INSERT OR IGNORE INTO list_members (list_id, contact_id) VALUES (?,?)", (list_id, contact_id))
            wants_consent = _first(row, _CONSENT_COLS).lower() in _TRUTHY
            source = row.get("consent_source", "").strip() or default_source
            current = conn.execute("SELECT consent_status FROM contacts WHERE id=?", (contact_id,)).fetchone()["consent_status"]
            if wants_consent and current == "opted_out":
                report["blocked_opted_out"] += 1  # sticky: an import never overrides an opt-out
            elif wants_consent and source:
                at = _parse_date(row.get("consent_date", "")) or store.now()
                contacts._apply_opt_in(conn, contact_id, source, row.get("consent_evidence", ""), at, reconsent=False)
                report["opted_in"] += 1
            elif current != "opted_in":
                report["no_consent"] += 1
    return report
