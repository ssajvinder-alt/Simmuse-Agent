"""SQLite store for WhatsApp marketing (contacts, consent ledger, templates, campaigns, inbox).

One database per profile at ``<HERMES_HOME>/whatsapp_marketing/marketing.db``, resolved at CALL
time (one process serves many profiles). The consent ledger is append-only: a contact's current
consent is the newest ledger row, mirrored on ``contacts.consent_status`` for cheap filtering.
"""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any, Iterator

from hermes_constants import get_hermes_home

SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    phone TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '[]',
    attrs TEXT NOT NULL DEFAULT '{}',
    consent_status TEXT NOT NULL DEFAULT 'none',
    consent_at REAL,
    consent_source TEXT NOT NULL DEFAULT '',
    last_inbound_at REAL,
    last_marketing_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_contacts_consent ON contacts(consent_status);
CREATE TABLE IF NOT EXISTS consent_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    event TEXT NOT NULL CHECK (event IN ('opt_in', 'opt_out')),
    source TEXT NOT NULL,
    evidence TEXT NOT NULL DEFAULT '',
    at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_consent_contact ON consent_events(contact_id, id);
CREATE TABLE IF NOT EXISTS lists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS list_members (
    list_id INTEGER NOT NULL REFERENCES lists(id) ON DELETE CASCADE,
    contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    PRIMARY KEY (list_id, contact_id)
);
CREATE TABLE IF NOT EXISTS templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    language TEXT NOT NULL,
    category TEXT NOT NULL,
    components TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'DRAFT',
    meta_id TEXT NOT NULL DEFAULT '',
    reason TEXT NOT NULL DEFAULT '',
    updated_at REAL NOT NULL,
    UNIQUE (name, language)
);
CREATE TABLE IF NOT EXISTS campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    template_name TEXT NOT NULL,
    language TEXT NOT NULL,
    list_id INTEGER,
    segment TEXT NOT NULL DEFAULT '{}',
    params TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'draft',
    scheduled_at REAL,
    started_at REAL,
    finished_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS campaign_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    phone TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    wamid TEXT,
    error_code TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    sent_at REAL,
    delivered_at REAL,
    read_at REAL,
    replied_at REAL,
    UNIQUE (campaign_id, contact_id)
);
CREATE INDEX IF NOT EXISTS idx_cm_campaign ON campaign_messages(campaign_id, status);
CREATE INDEX IF NOT EXISTS idx_cm_wamid ON campaign_messages(wamid);
CREATE TABLE IF NOT EXISTS inbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER REFERENCES contacts(id) ON DELETE SET NULL,
    phone TEXT NOT NULL,
    direction TEXT NOT NULL CHECK (direction IN ('in', 'out')),
    wamid TEXT,
    kind TEXT NOT NULL DEFAULT 'text',
    body TEXT NOT NULL DEFAULT '',
    at REAL NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    campaign_id INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_inbox_wamid ON inbox(wamid) WHERE wamid IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_inbox_phone ON inbox(phone, at);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""

JSON_COLUMNS: dict[str, Any] = {"tags": [], "attrs": {}, "components": [], "segment": {}, "params": []}


def db_path() -> Path:
    return get_hermes_home() / "whatsapp_marketing" / "marketing.db"


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open the active profile's database (created on first use) in one write transaction:
    commits on clean exit, rolls back on any exception."""
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=30, isolation_level=None)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(SCHEMA)
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")


def row_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out = dict(row)
    for col, default in JSON_COLUMNS.items():
        if col in out:
            try:
                out[col] = json.loads(out[col]) if out[col] else default
            except (TypeError, ValueError):
                out[col] = default
    return out


def rows(cursor: sqlite3.Cursor) -> list[dict[str, Any]]:
    return [row_dict(r) for r in cursor.fetchall()]  # type: ignore[misc]


def now() -> float:
    return time.time()
