"""Operations shared by the agent tools and the desktop REST API.

Policy lives here, once:
  * a comment reply is only ever *drafted* by the agent; posting happens in :func:`approve_reply`,
    which only the human-facing surfaces (desktop API / CLI) call, and only with the exact text the
    person saw;
  * uploads default to ``private`` and read only video-typed files.
"""

from __future__ import annotations

import json
from typing import Any, Optional

from plugins.youtube import auth, client, store, upload


class ServiceError(Exception):
    """A request the caller got wrong (bad id, wrong state); maps to HTTP 4xx."""


# ── status ───────────────────────────────────────────────────────────────────

def status() -> dict[str, Any]:
    out: dict[str, Any] = {"configured": auth.is_configured(), "connected": auth.is_connected(),
                           "client_id": auth.client_id(), "channel": None, "error": ""}
    if out["connected"]:
        try:
            out["channel"] = client.get_channel()
        except (auth.YouTubeAuthError, client.YouTubeAPIError) as exc:
            out["error"] = str(exc)
            out["connected"] = out["connected"] and not getattr(exc, "reauth", False)
    return out


# ── comment replies: draft -> human approval -> post ────────────────────────

def queue_reply(comment_id: str, text: str, *, video_id: str = "", author: str = "", original_text: str = "") -> dict[str, Any]:
    text = text.strip()
    if not comment_id or not text:
        raise ServiceError("comment_id and text are required")
    if len(text) > 10_000:
        raise ServiceError("Replies are limited to 10,000 characters")
    with store.db() as conn:
        existing = conn.execute("SELECT id FROM replies WHERE comment_id=? AND status='pending'", (comment_id,)).fetchone()
        if existing:  # one open draft per comment: a revision replaces it
            conn.execute("UPDATE replies SET draft=? WHERE id=?", (text, existing["id"]))
            rid = existing["id"]
        else:
            rid = conn.execute(
                "INSERT INTO replies (comment_id, video_id, author, original_text, draft, created) VALUES (?,?,?,?,?,?)",
                (comment_id, video_id, author, original_text, text, store.now())).lastrowid
        return store.row(conn.execute("SELECT * FROM replies WHERE id=?", (rid,)).fetchone())  # type: ignore[return-value]


def list_replies(status_filter: str = "") -> list[dict[str, Any]]:
    with store.db() as conn:
        if status_filter:
            return store.rows(conn.execute("SELECT * FROM replies WHERE status=? ORDER BY id DESC", (status_filter,)))
        return store.rows(conn.execute("SELECT * FROM replies ORDER BY id DESC LIMIT 200"))


def _get_reply(conn, reply_id: int) -> dict[str, Any]:
    r = store.row(conn.execute("SELECT * FROM replies WHERE id=?", (reply_id,)).fetchone())
    if r is None:
        raise ServiceError(f"No reply draft {reply_id}")
    return r


def edit_reply(reply_id: int, text: str) -> dict[str, Any]:
    text = text.strip()
    if not text:
        raise ServiceError("text is required")
    with store.db() as conn:
        r = _get_reply(conn, reply_id)
        if r["status"] not in ("pending", "failed"):
            raise ServiceError(f"A {r['status']} reply cannot be edited")
        conn.execute("UPDATE replies SET draft=?, status='pending', error='' WHERE id=?", (text, reply_id))
        return _get_reply(conn, reply_id)


def reject_reply(reply_id: int) -> dict[str, Any]:
    with store.db() as conn:
        r = _get_reply(conn, reply_id)
        if r["status"] == "posted":
            raise ServiceError("Already posted")
        conn.execute("UPDATE replies SET status='rejected', decided=? WHERE id=?", (store.now(), reply_id))
        return _get_reply(conn, reply_id)


def approve_reply(reply_id: int, approved_text: str) -> dict[str, Any]:
    """Post a pending draft. ``approved_text`` must equal the stored draft: the human approves what
    they saw, so a draft revised after they looked cannot be posted by a stale click."""
    with store.db() as conn:
        r = _get_reply(conn, reply_id)
        if r["status"] not in ("pending", "failed"):
            raise ServiceError(f"A {r['status']} reply cannot be approved")
        if approved_text.strip() != r["draft"]:
            raise ServiceError("The draft changed since you reviewed it; review the new text and approve again.")
        try:
            posted = client.post_reply(r["comment_id"], r["draft"])
        except (client.YouTubeAPIError, auth.YouTubeAuthError) as exc:
            conn.execute("UPDATE replies SET status='failed', error=? WHERE id=?", (str(exc), reply_id))
            conn.commit()
            raise
        conn.execute("UPDATE replies SET status='posted', posted_id=?, error='', decided=? WHERE id=?",
                     (posted["id"], store.now(), reply_id))
        return _get_reply(conn, reply_id)


# ── content calendar ────────────────────────────────────────────────────────

def _check_calendar(entry: dict[str, Any]) -> None:
    if "status" in entry and entry["status"] not in store.CALENDAR_STATUSES:
        raise ServiceError(f"status must be one of {store.CALENDAR_STATUSES}")
    if "date" in entry and not (isinstance(entry["date"], str) and len(entry["date"]) >= 10 and entry["date"][4] == "-"):
        raise ServiceError("date must be ISO 8601 (YYYY-MM-DD or a full timestamp)")


def calendar_add(date: str, title: str, *, description: str = "", tags: Optional[list[str]] = None,
                 status: str = "idea", video_id: str = "", notes: str = "") -> dict[str, Any]:
    _check_calendar({"date": date, "status": status})
    if not title.strip():
        raise ServiceError("title is required")
    with store.db() as conn:
        cid = conn.execute(
            "INSERT INTO calendar (date,title,description,tags,status,video_id,notes,created) VALUES (?,?,?,?,?,?,?,?)",
            (date, title.strip(), description, json.dumps(tags or []), status, video_id, notes, store.now())).lastrowid
        return store.row(conn.execute("SELECT * FROM calendar WHERE id=?", (cid,)).fetchone())  # type: ignore[return-value]


def calendar_list(start: str = "", end: str = "") -> list[dict[str, Any]]:
    with store.db() as conn:
        return store.rows(conn.execute(
            "SELECT * FROM calendar WHERE (?='' OR date>=?) AND (?='' OR date<=?) ORDER BY date, id",
            (start, start, end, end + "~" if end else "")))


def calendar_update(entry_id: int, **fields: Any) -> dict[str, Any]:
    allowed = {"date", "title", "description", "tags", "status", "video_id", "notes"}
    fields = {k: v for k, v in fields.items() if k in allowed and v is not None}
    _check_calendar(fields)
    if "tags" in fields:
        fields["tags"] = json.dumps(fields["tags"])
    with store.db() as conn:
        if conn.execute("SELECT 1 FROM calendar WHERE id=?", (entry_id,)).fetchone() is None:
            raise ServiceError(f"No calendar entry {entry_id}")
        if fields:
            sets = ", ".join(f"{k}=?" for k in fields)  # keys are filtered through ``allowed`` above
            conn.execute(f"UPDATE calendar SET {sets} WHERE id=?", (*fields.values(), entry_id))
        return store.row(conn.execute("SELECT * FROM calendar WHERE id=?", (entry_id,)).fetchone())  # type: ignore[return-value]


def calendar_delete(entry_id: int) -> dict[str, Any]:
    with store.db() as conn:
        if conn.execute("DELETE FROM calendar WHERE id=?", (entry_id,)).rowcount == 0:
            raise ServiceError(f"No calendar entry {entry_id}")
    return {"deleted": entry_id}


# ── uploads ─────────────────────────────────────────────────────────────────

def start_upload(path: str, title: str, *, description: str = "", tags: Optional[list[str]] = None,
                 category_id: str = "22", privacy_status: str = "private", publish_at: str = "",
                 made_for_kids: bool = False, background: bool = True) -> dict[str, Any]:
    """Queue a resumable upload of a local video file; returns the job (poll with :func:`get_upload`)."""
    try:
        media = upload.validate_media_path(path, upload.VIDEO_EXTENSIONS, "video")
        metadata = upload.build_metadata(title, description, tags, category_id, privacy_status, publish_at, made_for_kids)
    except upload.UploadError as exc:
        raise ServiceError(str(exc)) from exc
    with store.db() as conn:
        jid = conn.execute(
            "INSERT INTO uploads (path,title,metadata,total,created,updated) VALUES (?,?,?,?,?,?)",
            (str(media), title.strip(), json.dumps(metadata), media.stat().st_size, store.now(), store.now())).lastrowid
    if background:
        _spawn(jid)
    else:
        run_upload(jid)
    return get_upload(jid)


def resume_upload(job_id: int) -> dict[str, Any]:
    job = get_upload(job_id)
    if job["status"] not in ("failed", "queued"):
        raise ServiceError(f"A {job['status']} upload cannot be resumed")
    _spawn(job_id)
    return get_upload(job_id)


def _spawn(job_id: int) -> None:
    from agent.memory_provider import spawn_context_thread
    spawn_context_thread(run_upload, name=f"youtube-upload-{job_id}", args=(job_id,)).start()


def _set_upload(job_id: int, **fields: Any) -> None:
    sets = ", ".join(f"{k}=?" for k in (*fields, "updated"))
    with store.db() as conn:
        conn.execute(f"UPDATE uploads SET {sets} WHERE id=?", (*fields.values(), store.now(), job_id))


def run_upload(job_id: int) -> None:
    """Worker body (runs on a context-bound thread); records progress and the outcome on the job row."""
    from pathlib import Path
    job = _load_upload(job_id)
    _set_upload(job_id, status="uploading", error="")
    try:
        video = upload.upload_file(
            Path(job["path"]), job["metadata"], session_uri=job["session_uri"],
            progress=lambda sent, total: _set_upload(job_id, bytes_sent=sent, total=total),
            on_session=lambda uri: _set_upload(job_id, session_uri=uri))
    except Exception as exc:  # health: allow BLE001 -- any failure must land on the job row, not kill the thread silently
        _set_upload(job_id, status="failed", error=str(exc))
        return
    _set_upload(job_id, status="done", video_id=video.get("id", ""), bytes_sent=job["total"], session_uri="")


def _load_upload(job_id: int) -> dict[str, Any]:
    with store.db() as conn:
        job = store.row(conn.execute("SELECT * FROM uploads WHERE id=?", (job_id,)).fetchone())
    if job is None:
        raise ServiceError(f"No upload {job_id}")
    return job


def get_upload(job_id: int) -> dict[str, Any]:
    """Public view of a job: the resumable session URI is a bearer-style capability and stays internal."""
    job = _load_upload(job_id)
    job.pop("session_uri")
    return job


def list_uploads() -> list[dict[str, Any]]:
    with store.db() as conn:
        out = store.rows(conn.execute("SELECT * FROM uploads ORDER BY id DESC LIMIT 50"))
    for job in out:
        job.pop("session_uri")
    return out


def set_thumbnail_from_file(video_id: str, path: str) -> dict[str, Any]:
    import mimetypes
    try:
        media = upload.validate_media_path(path, upload.IMAGE_EXTENSIONS, "image")
        return client.set_thumbnail(video_id, media.read_bytes(), mimetypes.guess_type(media.name)[0] or "")
    except (upload.UploadError, ValueError) as exc:
        raise ServiceError(str(exc)) from exc
