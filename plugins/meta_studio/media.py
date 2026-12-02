"""Media library: public https URLs and local files registered for later publishing."""

from __future__ import annotations

import hashlib
import mimetypes
import shutil
import time
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote, urlparse

from plugins.meta_studio import config, store

# Instagram Content Publishing limits (images 8 MB; reels up to 300 MB at the time of writing).
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MAX_VIDEO_BYTES = 300 * 1024 * 1024


def _kind_for(name: str, mime: str) -> str:
    if mime.startswith("image/"):
        return "image"
    if mime.startswith("video/"):
        return "video"
    raise ValueError(f"Unsupported media type for {name!r}; use an image or a video.")


def add_media(*, url: str = "", path: str = "", tags: Optional[list[str]] = None, alt: str = "") -> dict[str, Any]:
    if bool(url) == bool(path):
        raise ValueError("Pass exactly one of url or path.")
    if url:
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("Media URLs must be public https:// addresses (Meta fetches them itself).")
        mime = mimetypes.guess_type(parsed.path)[0] or ""
        row = {"kind": _kind_for(url, mime), "url": url, "filename": Path(parsed.path).name, "mime": mime}
    else:
        source = Path(path).expanduser()
        if not source.is_file():
            raise FileNotFoundError(f"No such file: {path}")
        mime = mimetypes.guess_type(source.name)[0] or ""
        kind = _kind_for(source.name, mime)
        size = source.stat().st_size
        if size > (MAX_IMAGE_BYTES if kind == "image" else MAX_VIDEO_BYTES):
            raise ValueError(f"{source.name} is {size // 1024 // 1024} MB, over the {kind} limit for publishing.")
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        dest = config.studio_dir() / "media"
        dest.mkdir(exist_ok=True)
        stored = dest / f"{digest[:16]}{source.suffix.lower()}"
        if not stored.exists():
            shutil.copyfile(source, stored)
        row = {"kind": kind, "local_path": str(stored), "filename": stored.name, "mime": mime,
               "bytes": size, "sha256": digest}
    row.update(tags=list(tags or []), alt=alt, created_at=time.time())
    media_id = store.insert("media", row)
    return get_media(media_id)


def get_media(media_id: int) -> dict[str, Any]:
    row = store.one("SELECT * FROM media WHERE id = ?", [media_id])
    if row is None:
        raise KeyError(f"No media item {media_id}.")
    return row


def list_media(kind: str = "", tag: str = "") -> list[dict[str, Any]]:
    rows = store.query("SELECT * FROM media WHERE (? = '' OR kind = ?) ORDER BY id DESC", [kind, kind])
    return [r for r in rows if not tag or tag in r["tags"]]


def delete_media(media_id: int) -> None:
    row = get_media(media_id)
    in_use = [p["id"] for p in store.query("SELECT id, media_ids FROM posts WHERE status IN "
                                           "('draft','pending_approval','scheduled')")
              if media_id in p["media_ids"]]
    if in_use:
        raise ValueError(f"Media {media_id} is used by unpublished posts {in_use}; cancel them first.")
    store.execute("DELETE FROM media WHERE id = ?", [media_id])
    if row.get("local_path"):
        Path(row["local_path"]).unlink(missing_ok=True)


def public_url(item: dict[str, Any]) -> str:
    """The https URL Meta can fetch, or '' when the item is local-only and no public base is configured."""
    if item.get("url"):
        return item["url"]
    base = str(config.settings().get("media_public_base_url") or "").rstrip("/")
    return f"{base}/{quote(item['filename'])}" if base and item.get("local_path") else ""
