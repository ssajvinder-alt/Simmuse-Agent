"""Model tools for Meta Studio.

The model can draft, schedule (subject to ``meta_studio.post_approval``), sync and read. It has no
tool to approve a post or a reply and none to send a reply: those are human actions in the desktop
page. Handlers return JSON strings and turn expected failures into ``{"success": false, "error"}``.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Callable

from plugins.meta_studio import accounts, config, inbox, insights, media, publisher, store
from plugins.meta_studio.graph import GraphError, RateLimited, cooldown_remaining

_EXPECTED = (ValueError, KeyError, PermissionError, FileNotFoundError, GraphError,
             publisher.PublishBlocked, inbox.ReplyBlocked)


def check_requirements() -> bool:
    return config.is_configured()


def _ok(**payload: Any) -> str:
    return json.dumps({"success": True, **payload}, default=str)


def _fail(exc: Exception) -> str:
    extra = {"retry_after_seconds": int(exc.retry_after)} if isinstance(exc, RateLimited) else {}
    message = f"Missing or unknown value: {exc.args[0]}" if isinstance(exc, KeyError) and exc.args else str(exc)
    return json.dumps({"success": False, "error": message, **extra})


def _guarded(fn: Callable[[dict], str]) -> Callable[..., str]:
    def handler(args: dict, **_: Any) -> str:
        try:
            return fn(args or {})
        except _EXPECTED as exc:
            return _fail(exc)
    return handler


def _when(value: str) -> float:
    parsed = datetime.fromisoformat(value)
    return (parsed if parsed.tzinfo else parsed.astimezone()).timestamp()


def _status(args: dict) -> str:
    rows = accounts.list_accounts()
    token = config.user_token()
    pending = store.one("SELECT (SELECT COUNT(*) FROM posts WHERE status='pending_approval') AS posts, "
                        "(SELECT COUNT(*) FROM replies WHERE status='pending_approval') AS replies")
    for row in rows:
        row["published_last_24h"] = publisher.published_last_24h(row["page_id"])
    return _ok(connected=bool(token), accounts=rows, awaiting_human_approval=pending,
               rate_limit_cooldown_seconds=int(cooldown_remaining(token)) if token else 0,
               limits={k: config.settings()[k] for k in ("post_approval", "max_publishes_per_day", "max_replies_per_hour")})


def _posts(args: dict) -> str:
    action = args.get("action", "list")
    if action == "create":
        scheduled = _when(args["scheduled_at"]) if args.get("scheduled_at") else None
        post = publisher.create_post(
            platform=args["platform"], kind=args.get("kind", "post"), page_id=args.get("page_id", ""),
            caption=args.get("caption", ""), media_ids=args.get("media_ids") or [], link=args.get("link", ""),
            scheduled_at=scheduled, origin="agent")
        note = ("Waiting for a person to approve it in Meta Studio." if post["status"] == "pending_approval"
                else "Saved." if post["status"] == "draft" else "Scheduled.")
        return _ok(post=post, note=note)
    if action == "list":
        since = _when(args["from"]) if args.get("from") else 0
        until = _when(args["to"]) if args.get("to") else 0
        return _ok(posts=publisher.list_posts(args.get("status", ""), since, until))
    if action == "cancel":
        return _ok(post=publisher.cancel_post(int(args["post_id"]), "agent"))
    if action == "run_due":
        return _ok(**publisher.run_due())
    raise ValueError("action must be create, list, cancel or run_due.")


def _media(args: dict) -> str:
    action = args.get("action", "list")
    if action == "add":
        return _ok(media=media.add_media(url=args.get("url", ""), path=args.get("path", ""),
                                         tags=args.get("tags"), alt=args.get("alt", "")))
    if action == "list":
        return _ok(media=media.list_media(args.get("kind", ""), args.get("tag", "")))
    if action == "delete":
        media.delete_media(int(args["media_id"]))
        return _ok()
    raise ValueError("action must be add, list or delete.")


def _inbox(args: dict) -> str:
    action = args.get("action", "list")
    if action == "sync":
        return _ok(added=inbox.sync(args.get("page_id", "")))
    if action == "list":
        return _ok(items=inbox.list_inbox(args.get("status", "new"), args.get("kind", "")))
    if action == "draft_reply":
        reply = inbox.draft_reply(int(args["inbox_id"]), args["text"], origin="agent")
        return _ok(reply=reply, note="Draft saved. A person must approve it in Meta Studio before it is sent.")
    if action == "pending":
        return _ok(replies=inbox.list_replies("pending_approval"))
    raise ValueError("action must be sync, list, draft_reply or pending.")


def _insights(args: dict) -> str:
    if args.get("post_id"):
        return _ok(insights=insights.post_insights(int(args["post_id"])))
    return _ok(insights=insights.account_insights(args.get("page_id", ""), args.get("platform", "instagram"),
                                                  int(args.get("days", 7))))


def _schema(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {"name": name, "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required or []}}


_PAGE = {"page_id": {"type": "string", "description": "Facebook Page id; omit when only one account is connected."}}

TOOLS = (
    ("meta_studio_status", _schema(
        "meta_studio_status",
        "Show Meta Studio connection state, connected Pages and Instagram accounts, publishing quota use, any "
        "rate-limit cooldown, and how many drafts and replies wait for human approval.", {}), _status),
    ("meta_studio_posts", _schema(
        "meta_studio_posts",
        "Create, list, cancel and publish-when-due Facebook and Instagram posts, reels and stories. Posts you create "
        "may wait for a person's approval before they publish; you cannot approve them. Media must already be in the "
        "media library. 'run_due' publishes approved posts whose time has come (use it from a cron job).",
        {"action": {"type": "string", "enum": ["create", "list", "cancel", "run_due"]},
         "platform": {"type": "string", "enum": ["facebook", "instagram"]},
         "kind": {"type": "string", "enum": ["post", "reel", "story", "carousel"]},
         "caption": {"type": "string"}, "link": {"type": "string"},
         "media_ids": {"type": "array", "items": {"type": "integer"}},
         "scheduled_at": {"type": "string", "description": "ISO 8601 time; include the UTC offset."},
         "post_id": {"type": "integer"}, "status": {"type": "string"},
         "from": {"type": "string", "description": "ISO 8601 start for list (calendar view)."},
         "to": {"type": "string", "description": "ISO 8601 end for list."}, **_PAGE}, ["action"]), _posts),
    ("meta_studio_media", _schema(
        "meta_studio_media",
        "Media library: register a public https URL or a local file for publishing, list items, delete unused items.",
        {"action": {"type": "string", "enum": ["add", "list", "delete"]}, "url": {"type": "string"},
         "path": {"type": "string"}, "tags": {"type": "array", "items": {"type": "string"}},
         "alt": {"type": "string"}, "kind": {"type": "string", "enum": ["image", "video"]},
         "tag": {"type": "string"}, "media_id": {"type": "integer"}}, ["action"]), _media),
    ("meta_studio_inbox", _schema(
        "meta_studio_inbox",
        "Comment and direct-message inbox. 'sync' reads recent items from Meta, 'list' shows them, 'draft_reply' "
        "saves a proposed reply. Replies are only sent after a person approves them in Meta Studio.",
        {"action": {"type": "string", "enum": ["sync", "list", "draft_reply", "pending"]},
         "inbox_id": {"type": "integer"}, "text": {"type": "string"},
         "status": {"type": "string", "enum": ["new", "replied", "ignored"]},
         "kind": {"type": "string", "enum": ["comment", "dm"]}, **_PAGE}, ["action"]), _inbox),
    ("meta_studio_insights", _schema(
        "meta_studio_insights",
        "Read insights for a Facebook Page, an Instagram account (platform, days up to 30) or one published post (post_id).",
        {"platform": {"type": "string", "enum": ["facebook", "instagram"]}, "days": {"type": "integer"},
         "post_id": {"type": "integer"}, **_PAGE}), _insights),
)

HANDLERS = {name: _guarded(fn) for name, _, fn in TOOLS}
