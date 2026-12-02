"""Thin YouTube Data API v3 / YouTube Analytics API v2 client over HTTPS.

Every call carries a fresh bearer token from :mod:`plugins.youtube.auth`; a 401 triggers one forced
refresh and a single retry. Google error bodies are turned into :class:`YouTubeAPIError`.
Quota costs (Data API, default 10,000 units/day): list/get = 1, insert/update/delete = 50,
``videos.insert`` = 1600, ``thumbnails.set`` = 50, ``search`` = 100 (never used here).
"""

from __future__ import annotations

from typing import Any, Optional

import httpx

from plugins.youtube import auth, transport

DATA_API = "https://www.googleapis.com/youtube/v3"
UPLOAD_API = "https://www.googleapis.com/upload/youtube/v3"
ANALYTICS_API = "https://youtubeanalytics.googleapis.com/v2/reports"

THUMBNAIL_MAX_BYTES = 2 * 1024 * 1024
THUMBNAIL_TYPES = ("image/jpeg", "image/png", "image/gif")
PRIVACY_STATUSES = ("public", "unlisted", "private")
VIDEO_PARTS = "snippet,status,statistics,contentDetails"
DEFAULT_ANALYTICS_METRICS = "views,estimatedMinutesWatched,averageViewDuration,subscribersGained,subscribersLost,likes,comments"


class YouTubeAPIError(Exception):
    def __init__(self, status: int, message: str, reason: str = ""):
        super().__init__(f"YouTube API {status}{f' ({reason})' if reason else ''}: {message}")
        self.status, self.reason, self.message = status, reason, message


def _raise_for_error(resp: httpx.Response) -> None:
    if resp.status_code < 400:
        return
    reason, message = "", resp.text[:300]
    try:
        err = resp.json().get("error", {})
        if isinstance(err, dict):
            message = err.get("message", message)
            reasons = err.get("errors") or []
            reason = reasons[0].get("reason", "") if reasons else err.get("status", "")
    except (ValueError, AttributeError):
        pass
    raise YouTubeAPIError(resp.status_code, message, reason)


def authed_request(method: str, url: str, *, params: Optional[dict] = None, json: Any = None,
                   content: Any = None, headers: Optional[dict] = None,
                   raw: bool = False) -> httpx.Response | dict[str, Any]:
    """One authenticated call (refresh-and-retry once on 401). ``raw=True`` returns the response."""
    resp: httpx.Response | None = None
    for attempt in (0, 1):
        merged = {"Authorization": f"Bearer {auth.access_token(force_refresh=bool(attempt))}", **(headers or {})}
        with transport.new_client() as c:
            resp = c.request(method, url, params=params, json=json, content=content, headers=merged)
        if resp.status_code != 401:
            break
    assert resp is not None
    if raw:
        return resp
    _raise_for_error(resp)
    return resp.json() if resp.content else {}


def _data(method: str, resource: str, **kw: Any) -> dict[str, Any]:
    return authed_request(method, f"{DATA_API}/{resource}", **kw)  # type: ignore[return-value]


def _page(params: dict[str, Any], page_token: str = "", max_results: int = 25) -> dict[str, Any]:
    params["maxResults"] = max(1, min(int(max_results), 50))
    if page_token:
        params["pageToken"] = page_token
    return params


# ── channel + analytics ─────────────────────────────────────────────────────

def get_channel() -> dict[str, Any]:
    body = _data("GET", "channels", params={"part": "snippet,statistics,contentDetails,brandingSettings", "mine": "true"})
    items = body.get("items") or []
    if not items:
        raise YouTubeAPIError(404, "This Google account has no YouTube channel.", "channelNotFound")
    ch = items[0]
    snippet, stats = ch.get("snippet", {}), ch.get("statistics", {})
    return {
        "id": ch["id"], "title": snippet.get("title", ""), "description": snippet.get("description", ""),
        "custom_url": snippet.get("customUrl", ""), "published_at": snippet.get("publishedAt", ""),
        "thumbnail": ((snippet.get("thumbnails") or {}).get("default") or {}).get("url", ""),
        "uploads_playlist": ch.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", ""),
        "stats": {"subscribers": int(stats.get("subscriberCount", 0)), "views": int(stats.get("viewCount", 0)),
                  "videos": int(stats.get("videoCount", 0)),
                  "subscribers_hidden": bool(stats.get("hiddenSubscriberCount", False))},
    }


def query_analytics(start_date: str, end_date: str, *, metrics: str = DEFAULT_ANALYTICS_METRICS,
                    dimensions: str = "", filters: str = "", sort: str = "", max_results: int = 0) -> dict[str, Any]:
    """YouTube Analytics ``reports.query`` for the signed-in channel; dates are ``YYYY-MM-DD``."""
    params: dict[str, Any] = {"ids": "channel==MINE", "startDate": start_date, "endDate": end_date, "metrics": metrics}
    for key, value in (("dimensions", dimensions), ("filters", filters), ("sort", sort)):
        if value:
            params[key] = value
    if max_results:
        params["maxResults"] = int(max_results)
    body = authed_request("GET", ANALYTICS_API, params=params)
    cols = [c["name"] for c in body.get("columnHeaders", [])]  # type: ignore[union-attr]
    return {"columns": cols, "rows": body.get("rows", []),  # type: ignore[union-attr]
            "records": [dict(zip(cols, row)) for row in body.get("rows", [])]}  # type: ignore[union-attr]


# ── videos ──────────────────────────────────────────────────────────────────

def _video_view(v: dict[str, Any]) -> dict[str, Any]:
    sn, st, stats = v.get("snippet", {}), v.get("status", {}), v.get("statistics", {})
    thumbs = sn.get("thumbnails") or {}
    return {
        "id": v["id"], "title": sn.get("title", ""), "description": sn.get("description", ""),
        "tags": sn.get("tags", []), "category_id": sn.get("categoryId", ""), "published_at": sn.get("publishedAt", ""),
        "thumbnail": (thumbs.get("medium") or thumbs.get("default") or {}).get("url", ""),
        "privacy_status": st.get("privacyStatus", ""), "publish_at": st.get("publishAt", ""),
        "upload_status": st.get("uploadStatus", ""), "made_for_kids": st.get("madeForKids"),
        "duration": v.get("contentDetails", {}).get("duration", ""),
        "stats": {k: int(stats[k]) for k in ("viewCount", "likeCount", "commentCount") if k in stats},
    }


def get_videos(ids: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for i in range(0, len(ids), 50):
        body = _data("GET", "videos", params={"part": VIDEO_PARTS, "id": ",".join(ids[i:i + 50])})
        out.extend(_video_view(v) for v in body.get("items", []))
    return out


def list_videos(page_token: str = "", max_results: int = 25) -> dict[str, Any]:
    """Channel uploads, newest first, via the uploads playlist (1 quota unit, vs 100 for search)."""
    uploads = get_channel()["uploads_playlist"]
    page = _data("GET", "playlistItems", params=_page({"part": "contentDetails", "playlistId": uploads}, page_token, max_results))
    ids = [i["contentDetails"]["videoId"] for i in page.get("items", [])]
    return {"videos": get_videos(ids) if ids else [], "next_page_token": page.get("nextPageToken", ""),
            "total": page.get("pageInfo", {}).get("totalResults", 0)}


def update_video(video_id: str, *, title: Optional[str] = None, description: Optional[str] = None,
                 tags: Optional[list[str]] = None, category_id: Optional[str] = None,
                 privacy_status: Optional[str] = None, publish_at: Optional[str] = None) -> dict[str, Any]:
    """Patch metadata. ``videos.update`` replaces whole parts, so the current snippet/status are read
    first and only the given fields change. ``publish_at`` (RFC 3339) schedules a private video;
    ``publish_at=""`` clears a schedule."""
    if privacy_status is not None and privacy_status not in PRIVACY_STATUSES:
        raise ValueError(f"privacy_status must be one of {PRIVACY_STATUSES}")
    current = _data("GET", "videos", params={"part": "snippet,status", "id": video_id}).get("items") or []
    if not current:
        raise YouTubeAPIError(404, f"Video {video_id} not found.", "videoNotFound")
    snippet, status = dict(current[0]["snippet"]), dict(current[0]["status"])
    for key, value in (("title", title), ("description", description), ("tags", tags), ("categoryId", category_id)):
        if value is not None:
            snippet[key] = value
    if publish_at:
        status["privacyStatus"], status["publishAt"] = "private", publish_at
    elif publish_at == "":
        status.pop("publishAt", None)
    if privacy_status is not None:
        if publish_at:
            raise ValueError("A scheduled video must be private until it publishes; drop privacy_status.")
        status["privacyStatus"] = privacy_status
    snippet.pop("thumbnails", None)
    body = {"id": video_id, "snippet": snippet, "status": {k: status[k] for k in
            ("privacyStatus", "publishAt", "selfDeclaredMadeForKids", "embeddable", "license", "publicStatsViewable") if k in status}}
    return _video_view(_data("PUT", "videos", params={"part": "snippet,status"}, json=body))


def set_thumbnail(video_id: str, data: bytes, content_type: str) -> dict[str, Any]:
    if content_type not in THUMBNAIL_TYPES:
        raise ValueError(f"Thumbnail must be one of {THUMBNAIL_TYPES}")
    if len(data) > THUMBNAIL_MAX_BYTES:
        raise ValueError("Thumbnail must be 2 MB or smaller.")
    body = authed_request("POST", f"{UPLOAD_API}/thumbnails/set", params={"videoId": video_id, "uploadType": "media"},
                          content=data, headers={"Content-Type": content_type})
    items = body.get("items") or []  # type: ignore[union-attr]
    return {"video_id": video_id, "thumbnails": items[0] if items else {}}


# ── playlists ───────────────────────────────────────────────────────────────

def _playlist_view(p: dict[str, Any]) -> dict[str, Any]:
    sn = p.get("snippet", {})
    return {"id": p["id"], "title": sn.get("title", ""), "description": sn.get("description", ""),
            "privacy_status": p.get("status", {}).get("privacyStatus", ""),
            "item_count": p.get("contentDetails", {}).get("itemCount", 0)}


def list_playlists(page_token: str = "", max_results: int = 25) -> dict[str, Any]:
    body = _data("GET", "playlists", params=_page({"part": "snippet,status,contentDetails", "mine": "true"}, page_token, max_results))
    return {"playlists": [_playlist_view(p) for p in body.get("items", [])], "next_page_token": body.get("nextPageToken", "")}


def create_playlist(title: str, description: str = "", privacy_status: str = "private") -> dict[str, Any]:
    body = {"snippet": {"title": title, "description": description}, "status": {"privacyStatus": privacy_status}}
    return _playlist_view(_data("POST", "playlists", params={"part": "snippet,status"}, json=body))


def update_playlist(playlist_id: str, *, title: Optional[str] = None, description: Optional[str] = None,
                    privacy_status: Optional[str] = None) -> dict[str, Any]:
    current = _data("GET", "playlists", params={"part": "snippet,status", "id": playlist_id}).get("items") or []
    if not current:
        raise YouTubeAPIError(404, f"Playlist {playlist_id} not found.", "playlistNotFound")
    snippet, status = current[0]["snippet"], current[0]["status"]
    new_snippet = {"title": title if title is not None else snippet.get("title", ""),
                   "description": description if description is not None else snippet.get("description", "")}
    new_status = {"privacyStatus": privacy_status or status.get("privacyStatus", "private")}
    return _playlist_view(_data("PUT", "playlists", params={"part": "snippet,status"},
                                json={"id": playlist_id, "snippet": new_snippet, "status": new_status}))


def delete_playlist(playlist_id: str) -> dict[str, Any]:
    _data("DELETE", "playlists", params={"id": playlist_id})
    return {"deleted": playlist_id}


def list_playlist_items(playlist_id: str, page_token: str = "", max_results: int = 50) -> dict[str, Any]:
    body = _data("GET", "playlistItems", params=_page({"part": "snippet,contentDetails", "playlistId": playlist_id}, page_token, max_results))
    items = [{"id": i["id"], "video_id": i["contentDetails"]["videoId"], "title": i["snippet"].get("title", ""),
              "position": i["snippet"].get("position", 0)} for i in body.get("items", [])]
    return {"items": items, "next_page_token": body.get("nextPageToken", "")}


def add_playlist_item(playlist_id: str, video_id: str, position: Optional[int] = None) -> dict[str, Any]:
    snippet: dict[str, Any] = {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}
    if position is not None:
        snippet["position"] = int(position)
    body = _data("POST", "playlistItems", params={"part": "snippet"}, json={"snippet": snippet})
    return {"id": body["id"], "playlist_id": playlist_id, "video_id": video_id}


def remove_playlist_item(item_id: str) -> dict[str, Any]:
    _data("DELETE", "playlistItems", params={"id": item_id})
    return {"deleted": item_id}


# ── comments ────────────────────────────────────────────────────────────────

def list_comment_threads(video_id: str = "", page_token: str = "", max_results: int = 25, order: str = "time") -> dict[str, Any]:
    """Top-level comments (with their replies) for a video, or the whole channel when ``video_id`` is empty."""
    channel_id = "" if video_id else get_channel()["id"]
    params = {"part": "snippet,replies", "order": order, "textFormat": "plainText"}
    params["videoId" if video_id else "allThreadsRelatedToChannelId"] = video_id or channel_id
    body = _data("GET", "commentThreads", params=_page(params, page_token, max_results))
    threads = []
    for t in body.get("items", []):
        top = t["snippet"]["topLevelComment"]
        threads.append({
            "thread_id": t["id"], "comment_id": top["id"], "video_id": t["snippet"].get("videoId", video_id),
            "author": top["snippet"].get("authorDisplayName", ""), "text": top["snippet"].get("textDisplay", ""),
            "likes": top["snippet"].get("likeCount", 0), "published_at": top["snippet"].get("publishedAt", ""),
            "reply_count": t["snippet"].get("totalReplyCount", 0), "can_reply": t["snippet"].get("canReply", True),
            "replies": [{"id": r["id"], "author": r["snippet"].get("authorDisplayName", ""),
                         "text": r["snippet"].get("textDisplay", "")} for r in (t.get("replies") or {}).get("comments", [])]})
    return {"threads": threads, "next_page_token": body.get("nextPageToken", "")}


def post_reply(parent_comment_id: str, text: str) -> dict[str, Any]:
    """Publish a reply. Only :mod:`plugins.youtube.service` calls this, after a human approval."""
    body = _data("POST", "comments", params={"part": "snippet"},
                 json={"snippet": {"parentId": parent_comment_id, "textOriginal": text}})
    return {"id": body["id"], "parent_id": parent_comment_id}
