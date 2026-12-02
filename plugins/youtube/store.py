"""Local state for the YouTube plugin: reply approval queue, content calendar, upload jobs.

Lives in ``<hermes home>/plugin-data/youtube/data.db`` (``plugins.plugin_storage``), so it follows the
active profile. Holds no credentials.
"""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from typing import Any, Iterator, Optional

from plugins.plugin_storage import plugin_db

PLUGIN = "youtube"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS replies (
  id INTEGER PRIMARY KEY AUTOINCREMENT, comment_id TEXT NOT NULL, video_id TEXT NOT NULL DEFAULT '',
  author TEXT NOT NULL DEFAULT '', original_text TEXT NOT NULL DEFAULT '', draft TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending', error TEXT NOT NULL DEFAULT '', posted_id TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL, decided REAL);
CREATE TABLE IF NOT EXISTS calendar (
  id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
  tags TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'idea', video_id TEXT NOT NULL DEFAULT '',
  notes TEXT NOT NULL DEFAULT '', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS uploads (
  id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT NOT NULL, title TEXT NOT NULL, metadata TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'queued', session_uri TEXT NOT NULL DEFAULT '', bytes_sent INTEGER NOT NULL DEFAULT 0,
  total INTEGER NOT NULL DEFAULT 0, video_id TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '',
  created REAL NOT NULL, updated REAL NOT NULL);
"""

CALENDAR_STATUSES = ("idea", "scripted", "scheduled", "published", "skipped")
REPLY_STATUSES = ("pending", "posted", "rejected", "failed")


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = plugin_db(PLUGIN)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(_SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def row(r: Optional[sqlite3.Row]) -> Optional[dict[str, Any]]:
    if r is None:
        return None
    out = dict(r)
    if "tags" in out:
        out["tags"] = json.loads(out["tags"] or "[]")
    if "metadata" in out:
        out["metadata"] = json.loads(out["metadata"] or "{}")
    return out


def rows(cursor: sqlite3.Cursor) -> list[dict[str, Any]]:
    return [row(r) for r in cursor.fetchall()]  # type: ignore[misc]


def now() -> float:
    return time.time()
