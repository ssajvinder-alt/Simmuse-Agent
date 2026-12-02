"""Resumable video upload (``uploadType=resumable``) with chunking, status probing and bounded retries.

Protocol: POST metadata -> session URI (``Location``); PUT chunks with ``Content-Range``; a 308 means
"keep going" and its ``Range`` header says how much the server holds; after a network error or 5xx a
``Content-Range: bytes */<total>`` probe asks the server where to resume.
"""

from __future__ import annotations

import mimetypes
import time
from pathlib import Path
from typing import Any, Callable, Optional

import httpx

from plugins.youtube import client

CHUNK_SIZE = 8 * 1024 * 1024  # must be a multiple of 256 KiB
MAX_RETRIES = 5
VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mpeg", ".mpg", ".wmv", ".flv", ".3gp"})
IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".gif"})

ProgressFn = Callable[[int, int], None]


class UploadError(Exception):
    pass


def validate_media_path(path: str, extensions: frozenset[str], kind: str) -> Path:
    """Resolve *path* and refuse anything that is not a regular file of the expected media type, so
    the upload tools cannot be pointed at arbitrary files (keys, dotfiles, documents)."""
    p = Path(path).expanduser().resolve()
    if p.suffix.lower() not in extensions:
        raise UploadError(f"Not a {kind} file ({', '.join(sorted(extensions))}): {p.name}")
    if not p.is_file():
        raise UploadError(f"{kind.capitalize()} file not found: {p}")
    return p


def build_metadata(title: str, description: str = "", tags: Optional[list[str]] = None, category_id: str = "22",
                   privacy_status: str = "private", publish_at: str = "", made_for_kids: bool = False) -> dict[str, Any]:
    if privacy_status not in client.PRIVACY_STATUSES:
        raise UploadError(f"privacy_status must be one of {client.PRIVACY_STATUSES}")
    if not title.strip():
        raise UploadError("A title is required.")
    status: dict[str, Any] = {"privacyStatus": privacy_status, "selfDeclaredMadeForKids": made_for_kids}
    if publish_at:
        status.update(privacyStatus="private", publishAt=publish_at)  # scheduling requires private
    return {"snippet": {"title": title.strip(), "description": description, "tags": tags or [], "categoryId": category_id},
            "status": status}


def start_session(file_size: int, content_type: str, metadata: dict[str, Any]) -> str:
    resp = client.authed_request(
        "POST", f"{client.UPLOAD_API}/videos", params={"uploadType": "resumable", "part": "snippet,status"},
        json=metadata, headers={"X-Upload-Content-Length": str(file_size), "X-Upload-Content-Type": content_type},
        raw=True)
    assert isinstance(resp, httpx.Response)
    client._raise_for_error(resp)
    location = resp.headers.get("Location")
    if not location:
        raise UploadError("YouTube did not return an upload session URI.")
    return location


def _bytes_received(resp: httpx.Response) -> int:
    """Bytes the server holds, from a 308's ``Range: bytes=0-N`` header (absent = nothing yet)."""
    rng = resp.headers.get("Range", "")
    return int(rng.rsplit("-", 1)[1]) + 1 if rng.startswith("bytes=") else 0


def _put(session_uri: str, content: bytes, content_range: str) -> httpx.Response:
    # Retries 401 once through authed_request's refresh path.
    resp = client.authed_request("PUT", session_uri, content=content, headers={"Content-Range": content_range}, raw=True)
    assert isinstance(resp, httpx.Response)
    return resp


def upload_file(path: Path, metadata: dict[str, Any], *, session_uri: str = "", progress: Optional[ProgressFn] = None,
                on_session: Optional[Callable[[str], None]] = None, chunk_size: int = 0,
                sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Upload *path*; pass a previous ``session_uri`` to resume. Returns the created video resource."""
    chunk_size = chunk_size or CHUNK_SIZE
    total = path.stat().st_size
    if total == 0:
        raise UploadError("The video file is empty.")
    content_type = mimetypes.guess_type(path.name)[0] or "video/*"
    if not session_uri:
        session_uri = start_session(total, content_type, metadata)
    if on_session:
        on_session(session_uri)
    sent, done = _probe(session_uri, total)
    if done is not None:
        return done
    failures = 0
    with path.open("rb") as fh:
        while True:
            fh.seek(sent)
            chunk = fh.read(chunk_size)
            end = sent + len(chunk) - 1
            try:
                resp = _put(session_uri, chunk, f"bytes {sent}-{end}/{total}")
            except httpx.TransportError:
                resp = None
            if resp is not None and resp.status_code in (200, 201):
                if progress:
                    progress(total, total)
                return resp.json()
            if resp is not None and resp.status_code == 308:
                failures, sent = 0, max(sent, _bytes_received(resp))
            elif resp is not None and resp.status_code < 500 and resp.status_code != 429:
                client._raise_for_error(resp)
                raise UploadError(f"Unexpected upload response {resp.status_code}")
            else:  # network error, 5xx or 429: ask the server where to resume, with backoff
                failures += 1
                if failures > MAX_RETRIES:
                    raise UploadError("Upload failed after repeated errors; resume it later.")
                sleep(min(2 ** failures, 30))
                sent, done = _probe(session_uri, total)
                if done is not None:
                    return done
            if progress:
                progress(sent, total)


def _probe(session_uri: str, total: int) -> tuple[int, Optional[dict[str, Any]]]:
    """Ask the session how much it already holds: ``(bytes, None)``, or ``(total, video)`` if it finished."""
    resp = _put(session_uri, b"", f"bytes */{total}")
    if resp.status_code == 308:
        return _bytes_received(resp), None
    if resp.status_code in (200, 201):
        return total, resp.json()
    client._raise_for_error(resp)
    raise UploadError(f"Unexpected upload status response {resp.status_code}")
