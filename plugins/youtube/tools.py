"""Agent-facing tools for the youtube plugin (toolset ``youtube``).

  youtube_read         read-only: status, channel, analytics, videos, playlists, comments, reply queue, uploads
  youtube_manage       change things: video metadata/schedule, thumbnails, uploads, playlists
  youtube_draft_reply  queue a comment reply for HUMAN approval (the agent cannot post it)
  youtube_calendar     the local content calendar (ideas, scheduled and published videos)

No tool here can approve or post a comment reply; that is only reachable from the Studio page / CLI.
"""

from __future__ import annotations

from typing import Any, Callable

from plugins.youtube import auth, client, service
from tools.registry import tool_error, tool_result

_ERRORS = (service.ServiceError, client.YouTubeAPIError, auth.YouTubeAuthError, ValueError)


def check_youtube_requirements() -> bool:
    """Reachability/opt-in: an OAuth client is saved for the profile this runs under."""
    return auth.is_configured()


def _str(description: str) -> dict[str, Any]:
    return {"type": "string", "description": description}


def _schema(name: str, description: str, properties: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required}}


def _run(table: dict[str, Callable[[dict], Any]], args: dict) -> str:
    action = str(args.get("action", ""))
    handler = table.get(action)
    if handler is None:
        return tool_error(f"Unknown action {action!r}. Use one of: {', '.join(sorted(table))}.")
    try:
        return tool_result(handler(args))
    except _ERRORS as exc:
        return tool_error(str(exc))


# ── youtube_read ─────────────────────────────────────────────────────────────

def _analytics(a: dict) -> Any:
    kw = {k: a[k] for k in ("metrics", "dimensions", "filters", "sort", "max_results") if a.get(k)}
    return client.query_analytics(a["start_date"], a["end_date"], **kw)


_READ: dict[str, Callable[[dict], Any]] = {
    "status": lambda a: service.status(),
    "channel": lambda a: client.get_channel(),
    "analytics": _analytics,
    "videos": lambda a: client.list_videos(a.get("page_token", ""), a.get("max_results", 25)),
    "video": lambda a: client.get_videos([a["video_id"]]),
    "playlists": lambda a: client.list_playlists(a.get("page_token", "")),
    "playlist_items": lambda a: client.list_playlist_items(a["playlist_id"], a.get("page_token", "")),
    "comments": lambda a: client.list_comment_threads(a.get("video_id", ""), a.get("page_token", ""), a.get("max_results", 25)),
    "replies": lambda a: {"replies": service.list_replies(a.get("reply_status", ""))},
    "uploads": lambda a: {"uploads": service.list_uploads()},
}

YOUTUBE_READ_SCHEMA = _schema(
    "youtube_read",
    "Read the signed-in YouTube channel. Actions: status (connection + channel), channel (overview and totals), "
    "analytics (start_date/end_date YYYY-MM-DD; optional metrics, dimensions such as day or video, filters, sort, "
    "max_results), videos (uploads, newest first), video (video_id), playlists, playlist_items (playlist_id), "
    "comments (video_id, or omit for the whole channel), replies (the local approval queue; optional reply_status "
    "pending|posted|rejected|failed), uploads (local upload jobs and progress). Paged actions take page_token.",
    {"action": {"type": "string", "enum": sorted(_READ)},
     "start_date": _str("Analytics start, YYYY-MM-DD."), "end_date": _str("Analytics end, YYYY-MM-DD."),
     "metrics": _str("Comma-separated Analytics metrics (default views, watch minutes, subscribers, likes, comments)."),
     "dimensions": _str("Comma-separated Analytics dimensions, e.g. day, video, country."),
     "filters": _str("Analytics filters, e.g. video==VIDEO_ID."), "sort": _str("Analytics sort, e.g. -views."),
     "max_results": {"type": "integer"}, "video_id": _str("Video id."), "playlist_id": _str("Playlist id."),
     "page_token": _str("Token from a previous page."), "reply_status": _str("Filter for the replies action.")},
    ["action"])


def handle_read(args: dict, **_kw: Any) -> str:
    return _run(_READ, args)


# ── youtube_manage ───────────────────────────────────────────────────────────

def _update_video(a: dict) -> Any:
    kw = {k: a[k] for k in ("title", "description", "tags", "category_id", "privacy_status", "publish_at") if k in a}
    return client.update_video(a["video_id"], **kw)


def _upload(a: dict) -> Any:
    return service.start_upload(
        a["path"], a["title"], description=a.get("description", ""), tags=a.get("tags"),
        category_id=a.get("category_id", "22"), privacy_status=a.get("privacy_status", "private"),
        publish_at=a.get("publish_at", ""), made_for_kids=bool(a.get("made_for_kids", False)))


_MANAGE: dict[str, Callable[[dict], Any]] = {
    "update_video": _update_video,
    "set_thumbnail": lambda a: service.set_thumbnail_from_file(a["video_id"], a["path"]),
    "upload_video": _upload,
    "upload_status": lambda a: service.get_upload(int(a["upload_id"])),
    "resume_upload": lambda a: service.resume_upload(int(a["upload_id"])),
    "create_playlist": lambda a: client.create_playlist(a["title"], a.get("description", ""), a.get("privacy_status", "private")),
    "update_playlist": lambda a: client.update_playlist(a["playlist_id"], title=a.get("title"),
                                                        description=a.get("description"), privacy_status=a.get("privacy_status")),
    "delete_playlist": lambda a: client.delete_playlist(a["playlist_id"]),
    "add_to_playlist": lambda a: client.add_playlist_item(a["playlist_id"], a["video_id"], a.get("position")),
    "remove_from_playlist": lambda a: client.remove_playlist_item(a["item_id"]),
}

YOUTUBE_MANAGE_SCHEMA = _schema(
    "youtube_manage",
    "Change the signed-in YouTube channel. Actions: update_video (video_id plus any of title, description, tags, "
    "category_id, privacy_status public|unlisted|private, publish_at RFC 3339 to schedule a private video, or "
    "publish_at \"\" to clear a schedule), set_thumbnail (video_id, path to a jpg/png/gif up to 2 MB), upload_video "
    "(path to a local video file, title; optional description, tags, category_id, privacy_status default private, "
    "publish_at, made_for_kids; runs in the background, poll with upload_status), upload_status / resume_upload "
    "(upload_id), create_playlist, update_playlist, delete_playlist, add_to_playlist (playlist_id, video_id), "
    "remove_from_playlist (item_id from playlist_items). Publishing public content or deleting playlists affects the "
    "live channel: confirm with the user first. Comment replies are not posted from here.",
    {"action": {"type": "string", "enum": sorted(_MANAGE)},
     "video_id": _str("Video id."), "playlist_id": _str("Playlist id."), "item_id": _str("Playlist item id."),
     "upload_id": {"type": "integer"}, "path": _str("Local file path."), "title": _str("Title."),
     "description": _str("Description."), "tags": {"type": "array", "items": {"type": "string"}},
     "category_id": _str("YouTube category id, e.g. 22 People & Blogs, 27 Education, 28 Science & Tech."),
     "privacy_status": {"type": "string", "enum": list(client.PRIVACY_STATUSES)},
     "publish_at": _str("RFC 3339 timestamp, e.g. 2026-12-24T15:00:00Z."),
     "made_for_kids": {"type": "boolean"}, "position": {"type": "integer"}},
    ["action"])


def handle_manage(args: dict, **_kw: Any) -> str:
    return _run(_MANAGE, args)


# ── youtube_draft_reply ──────────────────────────────────────────────────────

YOUTUBE_DRAFT_REPLY_SCHEMA = _schema(
    "youtube_draft_reply",
    "Draft a reply to a viewer comment and put it in the approval queue. Nothing is posted: the channel owner reviews "
    "and approves each reply in the Studio page. Re-drafting the same comment_id revises the open draft. Pass the "
    "original comment's author and text so the reviewer sees what is being answered.",
    {"comment_id": _str("Id of the comment to reply to (a top-level comment id)."), "text": _str("The reply text."),
     "video_id": _str("Video the comment is on."), "author": _str("Commenter's display name."),
     "original_text": _str("The comment being answered.")},
    ["comment_id", "text"])


def handle_draft_reply(args: dict, **_kw: Any) -> str:
    try:
        draft = service.queue_reply(args.get("comment_id", ""), args.get("text", ""), video_id=args.get("video_id", ""),
                                    author=args.get("author", ""), original_text=args.get("original_text", ""))
    except service.ServiceError as exc:
        return tool_error(str(exc))
    return tool_result(draft=draft, note="Queued for human approval; it will not be posted until the owner approves it.")


# ── youtube_calendar ─────────────────────────────────────────────────────────

_CALENDAR: dict[str, Callable[[dict], Any]] = {
    "list": lambda a: {"entries": service.calendar_list(a.get("start", ""), a.get("end", ""))},
    "add": lambda a: service.calendar_add(a["date"], a["title"], description=a.get("description", ""), tags=a.get("tags"),
                                          status=a.get("status", "idea"), video_id=a.get("video_id", ""), notes=a.get("notes", "")),
    "update": lambda a: service.calendar_update(int(a["entry_id"]), **{k: a.get(k) for k in
                                                ("date", "title", "description", "tags", "status", "video_id", "notes")}),
    "delete": lambda a: service.calendar_delete(int(a["entry_id"])),
}

YOUTUBE_CALENDAR_SCHEMA = _schema(
    "youtube_calendar",
    "Plan videos on the local content calendar (stored on this machine, not on YouTube). Actions: list (optional "
    "start/end dates), add (date, title; optional description, tags, status, video_id, notes), update (entry_id plus "
    "fields), delete (entry_id). Status is idea, scripted, scheduled, published or skipped.",
    {"action": {"type": "string", "enum": sorted(_CALENDAR)}, "entry_id": {"type": "integer"},
     "date": _str("ISO date or timestamp for the planned publish time."), "start": _str("List filter start."),
     "end": _str("List filter end."), "title": _str("Working title."), "description": _str("Draft description."),
     "tags": {"type": "array", "items": {"type": "string"}},
     "status": {"type": "string", "enum": list(("idea", "scripted", "scheduled", "published", "skipped"))},
     "video_id": _str("YouTube video id once it exists."), "notes": _str("Free-form notes.")},
    ["action"])


def handle_calendar(args: dict, **_kw: Any) -> str:
    return _run(_CALENDAR, args)
