"""Meta Studio REST API, mounted at /api/plugins/meta_studio/ (used by the desktop Meta Studio page).

This is the only surface that can approve posts, approve replies and send them: those are human
actions, and no model tool reaches them. Handlers are sync ``def`` so FastAPI runs the blocking
Graph calls on its thread pool.
"""

from __future__ import annotations

import functools
from datetime import datetime
from typing import Any, Callable, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from plugins.meta_studio import accounts, config, inbox, insights, media, publisher, store
from plugins.meta_studio.graph import AuthError, GraphError, RateLimited, cooldown_remaining

router = APIRouter()
HUMAN = "desktop-user"

_STATUS_FOR = ((RateLimited, 429), (AuthError, 401), (GraphError, 502), (publisher.PublishBlocked, 409),
               (inbox.ReplyBlocked, 409), (PermissionError, 403), (KeyError, 404), (FileNotFoundError, 404),
               (ValueError, 400))


def _api(fn: Callable[..., Any]) -> Callable[..., Any]:
    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            for kind, status in _STATUS_FOR:
                if isinstance(exc, kind):
                    detail = f"Not found: {exc.args[0]}" if isinstance(exc, KeyError) and exc.args else str(exc)
                    headers = {"Retry-After": str(int(exc.retry_after))} if isinstance(exc, RateLimited) else None
                    raise HTTPException(status, detail, headers=headers) from None
            raise
    return wrapper


class RedirectBody(BaseModel):
    redirect_url: str = Field(min_length=1)


class PostBody(BaseModel):
    platform: str
    kind: str = "post"
    page_id: str = ""
    caption: str = ""
    link: str = ""
    media_ids: list[int] = []
    scheduled_at: Optional[str] = None


class ApproveBody(BaseModel):
    scheduled_at: Optional[str] = None
    text: Optional[str] = None


class MediaBody(BaseModel):
    url: str = ""
    path: str = ""
    tags: list[str] = []
    alt: str = ""


class ReplyBody(BaseModel):
    inbox_id: int
    text: str


def _epoch(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return (parsed if parsed.tzinfo else parsed.astimezone()).timestamp()


@router.get("/status")
@_api
def status() -> dict[str, Any]:
    app_id, secret = config.app_credentials()
    token = config.user_token()
    cfg = config.settings()
    rows = accounts.list_accounts() if token else []
    for row in rows:
        row["published_last_24h"] = publisher.published_last_24h(row["page_id"])
    return {"app_configured": bool(app_id and secret), "redirect_configured": bool(cfg["oauth_redirect_uri"]),
            "connected": bool(token), "accounts": rows,
            "cooldown_seconds": int(cooldown_remaining(token)) if token else 0,
            "limits": {k: cfg[k] for k in ("post_approval", "max_publishes_per_day", "max_replies_per_hour")},
            "pending": store.one("SELECT (SELECT COUNT(*) FROM posts WHERE status='pending_approval') AS posts, "
                                 "(SELECT COUNT(*) FROM replies WHERE status='pending_approval') AS replies")}


@router.get("/oauth/url")
@_api
def oauth_url() -> dict[str, str]:
    return accounts.login_url()


@router.post("/oauth/complete")
@_api
def oauth_complete(body: RedirectBody) -> dict[str, Any]:
    code, state = accounts.parse_redirect(body.redirect_url)
    return {"accounts": accounts.complete_login(code, state)}


@router.get("/oauth/callback", response_class=HTMLResponse)
@_api
def oauth_callback(code: str = "", state: str = "", error: str = "") -> str:
    if error or not code:
        return "<p>Meta did not complete the connection. You can close this window and try again.</p>"
    accounts.complete_login(code, state)
    return "<p>Connected. You can close this window and return to Saju Rai.</p>"


@router.post("/oauth/disconnect")
@_api
def oauth_disconnect() -> dict[str, bool]:
    accounts.disconnect()
    return {"ok": True}


@router.post("/accounts/refresh")
@_api
def refresh_accounts() -> dict[str, Any]:
    return {"accounts": accounts.sync_accounts()}


@router.get("/posts")
@_api
def list_posts(status: str = "", since: Optional[str] = None, until: Optional[str] = None) -> dict[str, Any]:
    return {"posts": publisher.list_posts(status, _epoch(since) or 0, _epoch(until) or 0)}


@router.post("/posts")
@_api
def create_post(body: PostBody) -> dict[str, Any]:
    return {"post": publisher.create_post(
        platform=body.platform, kind=body.kind, page_id=body.page_id, caption=body.caption, link=body.link,
        media_ids=body.media_ids, scheduled_at=_epoch(body.scheduled_at), origin="human")}


@router.post("/posts/run-due")
@_api
def run_due() -> dict[str, Any]:
    return publisher.run_due()


@router.post("/posts/{post_id}/approve")
@_api
def approve_post(post_id: int, body: ApproveBody) -> dict[str, Any]:
    return {"post": publisher.approve_post(post_id, HUMAN, _epoch(body.scheduled_at))}


@router.post("/posts/{post_id}/publish")
@_api
def publish_post(post_id: int) -> dict[str, Any]:
    return {"post": publisher.publish_post(post_id)}


@router.post("/posts/{post_id}/cancel")
@_api
def cancel_post(post_id: int) -> dict[str, Any]:
    return {"post": publisher.cancel_post(post_id, HUMAN)}


@router.get("/media")
@_api
def list_media(kind: str = Query("")) -> dict[str, Any]:
    return {"media": media.list_media(kind)}


@router.post("/media")
@_api
def add_media(body: MediaBody) -> dict[str, Any]:
    return {"media": media.add_media(url=body.url, path=body.path, tags=body.tags, alt=body.alt)}


@router.delete("/media/{media_id}")
@_api
def delete_media(media_id: int) -> dict[str, bool]:
    media.delete_media(media_id)
    return {"ok": True}


@router.get("/inbox")
@_api
def list_inbox(status: str = "", kind: str = "") -> dict[str, Any]:
    return {"items": inbox.list_inbox(status, kind)}


@router.post("/inbox/sync")
@_api
def sync_inbox(page_id: str = "") -> dict[str, Any]:
    return {"added": inbox.sync(page_id)}


@router.get("/replies")
@_api
def list_replies(status: str = "pending_approval") -> dict[str, Any]:
    return {"replies": inbox.list_replies(status)}


@router.post("/replies")
@_api
def draft_reply(body: ReplyBody) -> dict[str, Any]:
    return {"reply": inbox.draft_reply(body.inbox_id, body.text, origin="human")}


@router.post("/replies/{reply_id}/approve-and-send")
@_api
def approve_and_send(reply_id: int, body: ApproveBody) -> dict[str, Any]:
    inbox.approve_reply(reply_id, HUMAN, body.text)
    return {"reply": inbox.send_reply(reply_id)}


@router.post("/replies/{reply_id}/reject")
@_api
def reject_reply(reply_id: int) -> dict[str, Any]:
    return {"reply": inbox.reject_reply(reply_id, HUMAN)}


@router.get("/insights")
@_api
def get_insights(page_id: str = "", platform: str = "instagram", days: int = 7, post_id: int = 0) -> dict[str, Any]:
    if post_id:
        return insights.post_insights(post_id)
    return insights.account_insights(page_id, platform, days)
