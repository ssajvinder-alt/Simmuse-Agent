"""SQLite state for Meta Studio (accounts, media, posts, inbox, replies, audit).

No credentials are stored here: tokens live in ``.env`` only. One database per profile home.
"""

from __future__ import annotations

import json
import sqlite3
import time
from contextlib import closing
from typing import Any, Iterable, Optional

from plugins.meta_studio.config import studio_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
  page_id TEXT PRIMARY KEY, page_name TEXT, ig_user_id TEXT, ig_username TEXT, connected_at REAL);
CREATE TABLE IF NOT EXISTS media (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, url TEXT, local_path TEXT, filename TEXT,
  mime TEXT, bytes INTEGER, sha256 TEXT, tags TEXT DEFAULT '[]', alt TEXT DEFAULT '', created_at REAL);
CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, page_id TEXT NOT NULL, platform TEXT NOT NULL, kind TEXT NOT NULL,
  caption TEXT DEFAULT '', media_ids TEXT DEFAULT '[]', link TEXT DEFAULT '', scheduled_at REAL,
  status TEXT NOT NULL, origin TEXT NOT NULL, approved_by TEXT, approved_at REAL, remote_id TEXT,
  permalink TEXT, error TEXT, attempts INTEGER DEFAULT 0, published_at REAL, created_at REAL, updated_at REAL);
CREATE INDEX IF NOT EXISTS posts_due ON posts(status, scheduled_at);
CREATE TABLE IF NOT EXISTS inbox (
  id INTEGER PRIMARY KEY AUTOINCREMENT, page_id TEXT NOT NULL, platform TEXT NOT NULL, kind TEXT NOT NULL,
  remote_id TEXT NOT NULL UNIQUE, thread_id TEXT, author_id TEXT, author_name TEXT, text TEXT,
  parent_ref TEXT, created_time REAL, status TEXT DEFAULT 'new');
CREATE TABLE IF NOT EXISTS replies (
  id INTEGER PRIMARY KEY AUTOINCREMENT, inbox_id INTEGER NOT NULL, text TEXT NOT NULL, text_sha TEXT NOT NULL,
  status TEXT NOT NULL, origin TEXT NOT NULL, approved_by TEXT, approved_at REAL, sent_at REAL,
  remote_id TEXT, error TEXT, created_at REAL);
CREATE TABLE IF NOT EXISTS oauth_states (state TEXT PRIMARY KEY, expires_at REAL);
CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, actor TEXT, action TEXT, detail TEXT);
"""

_JSON_COLUMNS = {"media_ids", "tags"}


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(studio_dir() / "studio.db")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def _row(row: Optional[sqlite3.Row]) -> Optional[dict[str, Any]]:
    if row is None:
        return None
    out = dict(row)
    for col in _JSON_COLUMNS & out.keys():
        out[col] = json.loads(out[col] or "[]")
    return out


def query(sql: str, args: Iterable[Any] = ()) -> list[dict[str, Any]]:
    with closing(_connect()) as conn:
        return [_row(r) for r in conn.execute(sql, tuple(args)).fetchall()]  # type: ignore[misc]


def one(sql: str, args: Iterable[Any] = ()) -> Optional[dict[str, Any]]:
    rows = query(sql, args)
    return rows[0] if rows else None


def execute(sql: str, args: Iterable[Any] = ()) -> int:
    """Run one write; returns the new row id (or affected row count for UPDATE/DELETE)."""
    with closing(_connect()) as conn, conn:
        cur = conn.execute(sql, tuple(args))
        return cur.lastrowid if sql.lstrip().upper().startswith("INSERT") else cur.rowcount


def insert(table: str, values: dict[str, Any]) -> int:
    values = {k: json.dumps(v) if k in _JSON_COLUMNS else v for k, v in values.items()}
    cols = ", ".join(values)
    return execute(f"INSERT INTO {table} ({cols}) VALUES ({', '.join('?' * len(values))})", values.values())


def update(table: str, row_id: int, values: dict[str, Any]) -> None:
    values = {k: json.dumps(v) if k in _JSON_COLUMNS else v for k, v in values.items()}
    sets = ", ".join(f"{k} = ?" for k in values)
    execute(f"UPDATE {table} SET {sets} WHERE id = ?", [*values.values(), row_id])


def audit(actor: str, action: str, **detail: Any) -> None:
    insert("audit", {"ts": time.time(), "actor": actor, "action": action, "detail": json.dumps(detail, default=str)})
