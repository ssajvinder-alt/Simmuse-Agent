"""YouTube dashboard plugin: REST routes mounted at ``/api/plugins/youtube/`` (used by the Desktop Studio page).

Thin wrappers over ``plugins.youtube.service`` / ``client`` / ``auth``, the same code the agent tools run.
Error mapping never uses 401/403: the desktop treats those from the gateway as "reconnect", so a
YouTube/Google auth failure travels as 424 with ``detail.code == "youtube_auth"``.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field

from plugins.youtube import auth, client, service

router = APIRouter()


def _call(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except auth.YouTubeAuthError as exc:
        raise HTTPException(424, {"code": "youtube_auth", "message": str(exc), "reauth": exc.reauth}) from exc
    except service.ServiceError as exc:
        raise HTTPException(400, {"code": "bad_request", "message": str(exc)}) from exc
    except ValueError as exc:
        raise HTTPException(400, {"code": "bad_request", "message": str(exc)}) from exc
    except client.YouTubeAPIError as exc:
        # Pass client mistakes through (404/409/...), but never 401/403 (see module docstring).
        code = exc.status if exc.status in (400, 404, 409, 413, 429) else 502
        raise HTTPException(code, {"code": "youtube_api", "message": exc.message, "reason": exc.reason,
                                   "upstream_status": exc.status}) from exc


# ── connection ───────────────────────────────────────────────────────────────

class SetupBody(BaseModel):
    client_id: str
    client_secret: str


@router.get("/status")
def get_status():
    return _call(service.status)


@router.post("/setup")
def post_setup(body: SetupBody):
    _call(lambda: auth.save_client(body.client_id, body.client_secret))
    return service.status()


@router.post("/auth/start")
def post_auth_start():
    return _call(auth.begin_login)


@router.get("/auth/status")
def get_auth_status(state: str):
    return auth.login_status(state)


@router.post("/auth/disconnect")
def post_disconnect():
    _call(auth.disconnect)
    return service.status()


# ── channel, analytics ───────────────────────────────────────────────────────

@router.get("/channel")
def get_channel():
    return _call(client.get_channel)


@router.get("/analytics")
def get_analytics(start_date: str, end_date: str, metrics: str = client.DEFAULT_ANALYTICS_METRICS,
                  dimensions: str = "", filters: str = "", sort: str = "", max_results: int = 0):
    return _call(lambda: client.query_analytics(start_date, end_date, metrics=metrics, dimensions=dimensions,
                                                filters=filters, sort=sort, max_results=max_results))


# ── videos ───────────────────────────────────────────────────────────────────

class VideoPatch(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    tags: Optional[list[str]] = None
    category_id: Optional[str] = None
    privacy_status: Optional[str] = None
    publish_at: Optional[str] = None


class UploadBody(BaseModel):
    path: str
    title: str
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    category_id: str = "22"
    privacy_status: str = "private"
    publish_at: str = ""
    made_for_kids: bool = False


class ThumbnailPath(BaseModel):
    path: str


@router.get("/videos")
def get_videos(page_token: str = "", max_results: int = Query(25, ge=1, le=50)):
    return _call(lambda: client.list_videos(page_token, max_results))


@router.get("/videos/{video_id}")
def get_video(video_id: str):
    videos = _call(lambda: client.get_videos([video_id]))
    if not videos:
        raise HTTPException(404, {"code": "youtube_api", "message": "Video not found"})
    return videos[0]


@router.patch("/videos/{video_id}")
def patch_video(video_id: str, body: VideoPatch):
    fields = body.model_dump(exclude_unset=True)
    return _call(lambda: client.update_video(video_id, **fields))


@router.post("/videos/{video_id}/thumbnail")
def post_thumbnail_file(video_id: str, file: UploadFile = File(...)):
    return _call(lambda: client.set_thumbnail(video_id, file.file.read(client.THUMBNAIL_MAX_BYTES + 1),
                                              file.content_type or ""))


@router.post("/videos/{video_id}/thumbnail-path")
def post_thumbnail_path(video_id: str, body: ThumbnailPath):
    return _call(lambda: service.set_thumbnail_from_file(video_id, body.path))


@router.post("/uploads")
def post_upload(body: UploadBody):
    return _call(lambda: service.start_upload(
        body.path, body.title, description=body.description, tags=body.tags, category_id=body.category_id,
        privacy_status=body.privacy_status, publish_at=body.publish_at, made_for_kids=body.made_for_kids))


@router.get("/uploads")
def get_uploads():
    return {"uploads": service.list_uploads()}


@router.get("/uploads/{upload_id}")
def get_upload(upload_id: int):
    return _call(lambda: service.get_upload(upload_id))


@router.post("/uploads/{upload_id}/resume")
def post_resume_upload(upload_id: int):
    return _call(lambda: service.resume_upload(upload_id))


# ── playlists ────────────────────────────────────────────────────────────────

class PlaylistBody(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    privacy_status: Optional[str] = None


class PlaylistItemBody(BaseModel):
    video_id: str
    position: Optional[int] = None


@router.get("/playlists")
def get_playlists(page_token: str = ""):
    return _call(lambda: client.list_playlists(page_token))


@router.post("/playlists")
def post_playlist(body: PlaylistBody):
    return _call(lambda: client.create_playlist(body.title or "", body.description or "", body.privacy_status or "private"))


@router.patch("/playlists/{playlist_id}")
def patch_playlist(playlist_id: str, body: PlaylistBody):
    return _call(lambda: client.update_playlist(playlist_id, title=body.title, description=body.description,
                                                privacy_status=body.privacy_status))


@router.delete("/playlists/{playlist_id}")
def delete_playlist(playlist_id: str):
    return _call(lambda: client.delete_playlist(playlist_id))


@router.get("/playlists/{playlist_id}/items")
def get_playlist_items(playlist_id: str, page_token: str = ""):
    return _call(lambda: client.list_playlist_items(playlist_id, page_token))


@router.post("/playlists/{playlist_id}/items")
def post_playlist_item(playlist_id: str, body: PlaylistItemBody):
    return _call(lambda: client.add_playlist_item(playlist_id, body.video_id, body.position))


@router.delete("/playlist-items/{item_id}")
def delete_playlist_item(item_id: str):
    return _call(lambda: client.remove_playlist_item(item_id))


# ── comments and the approval queue ──────────────────────────────────────────

class DraftBody(BaseModel):
    comment_id: str
    text: str
    video_id: str = ""
    author: str = ""
    original_text: str = ""


class ReplyText(BaseModel):
    text: str


@router.get("/comments")
def get_comments(video_id: str = "", page_token: str = "", max_results: int = Query(25, ge=1, le=50)):
    return _call(lambda: client.list_comment_threads(video_id, page_token, max_results))


@router.get("/replies")
def get_replies(status: str = ""):
    return {"replies": service.list_replies(status)}


@router.post("/replies")
def post_draft(body: DraftBody):
    return _call(lambda: service.queue_reply(body.comment_id, body.text, video_id=body.video_id,
                                             author=body.author, original_text=body.original_text))


@router.patch("/replies/{reply_id}")
def patch_reply(reply_id: int, body: ReplyText):
    return _call(lambda: service.edit_reply(reply_id, body.text))


@router.post("/replies/{reply_id}/approve")
def approve_reply(reply_id: int, body: ReplyText):
    """The human approval gate: ``text`` must be the draft exactly as the reviewer saw it."""
    return _call(lambda: service.approve_reply(reply_id, body.text))


@router.post("/replies/{reply_id}/reject")
def reject_reply(reply_id: int):
    return _call(lambda: service.reject_reply(reply_id))


# ── content calendar ─────────────────────────────────────────────────────────

class CalendarBody(BaseModel):
    date: Optional[str] = None
    title: Optional[str] = None
    description: Optional[str] = None
    tags: Optional[list[str]] = None
    status: Optional[str] = None
    video_id: Optional[str] = None
    notes: Optional[str] = None


@router.get("/calendar")
def get_calendar(start: str = "", end: str = ""):
    return {"entries": service.calendar_list(start, end)}


@router.post("/calendar")
def post_calendar(body: CalendarBody):
    return _call(lambda: service.calendar_add(
        body.date or "", body.title or "", description=body.description or "", tags=body.tags,
        status=body.status or "idea", video_id=body.video_id or "", notes=body.notes or ""))


@router.patch("/calendar/{entry_id}")
def patch_calendar(entry_id: int, body: CalendarBody):
    return _call(lambda: service.calendar_update(entry_id, **body.model_dump(exclude_unset=True)))


@router.delete("/calendar/{entry_id}")
def delete_calendar(entry_id: int):
    return _call(lambda: service.calendar_delete(entry_id))
