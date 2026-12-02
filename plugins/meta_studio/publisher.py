"""Posts: validate, queue, approve and publish through the official publishing endpoints.

Instagram has no native scheduling, so scheduled posts are held locally and published by
:func:`run_due` (driven by a cron job or the desktop page). The status transition
``scheduled -> publishing`` is a compare-and-set, so concurrent runners cannot double-post.
"""

from __future__ import annotations

import time
from typing import Any, Callable, Optional

from plugins.meta_studio import accounts, config, media as media_lib, store
from plugins.meta_studio.graph import GraphClient, GraphError, RateLimited

PLATFORMS = ("facebook", "instagram")
KINDS = ("post", "reel", "story", "carousel")
IG_CAPTION_MAX, IG_HASHTAG_MAX, IG_CAROUSEL_MAX = 2200, 30, 10
POLL_INTERVAL_S = 3.0
POLL_TIMEOUT_S = {"image": 60.0, "video": 600.0}
RATE_LIMIT_RETRY_S = 900
_sleep: Callable[[float], None] = time.sleep


class PublishBlocked(Exception):
    """A local policy gate (approval, quota, missing public URL), not a Meta error."""


def _items(media_ids: list[int]) -> list[dict[str, Any]]:
    return [media_lib.get_media(int(i)) for i in media_ids]


def _validate(platform: str, kind: str, caption: str, link: str, items: list[dict[str, Any]], account: dict) -> None:
    if platform not in PLATFORMS or kind not in KINDS:
        raise ValueError(f"platform must be one of {PLATFORMS} and kind one of {KINDS}.")
    kinds = [i["kind"] for i in items]
    if platform == "instagram":
        if not account.get("ig_user_id"):
            raise ValueError("This Page has no linked Instagram professional account.")
        if len(caption) > IG_CAPTION_MAX or caption.count("#") > IG_HASHTAG_MAX:
            raise ValueError(f"Instagram allows {IG_CAPTION_MAX} characters and {IG_HASHTAG_MAX} hashtags.")
        rules = {"post": (1, 1, None), "reel": (1, 1, "video"), "story": (1, 1, None),
                 "carousel": (2, IG_CAROUSEL_MAX, None)}[kind]
        if not rules[0] <= len(items) <= rules[1] or (rules[2] and set(kinds) != {rules[2]}):
            raise ValueError(f"An Instagram {kind} needs {rules[0]}-{rules[1]} media item(s)"
                             f"{' (video)' if rules[2] else ''}.")
    else:
        if kind == "carousel":
            raise ValueError("Facebook Pages have no carousel kind through this API; post one item at a time.")
        if kind == "post" and not (caption or link or items):
            raise ValueError("A Facebook post needs text, a link or media.")
        if kind in ("reel", "story") and len(items) != 1:
            raise ValueError(f"A Facebook {kind} needs exactly one media item.")
        if kind == "reel" and kinds != ["video"]:
            raise ValueError("A Facebook reel must be a video.")
        if kind == "post" and len(items) > 1:
            raise ValueError("Facebook posts here take at most one media item.")


def create_post(*, platform: str, kind: str, page_id: str = "", caption: str = "", media_ids: Optional[list[int]] = None,
                link: str = "", scheduled_at: Optional[float] = None, origin: str = "human") -> dict[str, Any]:
    account = accounts.resolve_account(page_id)
    items = _items(media_ids or [])
    _validate(platform, kind, caption, link, items, account)
    needs_approval = origin == "agent" and config.settings()["post_approval"] == "required"
    if needs_approval:
        status = "pending_approval"
    else:
        status = "scheduled" if scheduled_at else "draft"
    now = time.time()
    post_id = store.insert("posts", {
        "page_id": account["page_id"], "platform": platform, "kind": kind, "caption": caption,
        "media_ids": [i["id"] for i in items], "link": link, "scheduled_at": scheduled_at, "status": status,
        "origin": origin, "created_at": now, "updated_at": now})
    store.audit(origin, "post_created", post_id=post_id, status=status)
    return get_post(post_id)


def get_post(post_id: int) -> dict[str, Any]:
    post = store.one("SELECT * FROM posts WHERE id = ?", [post_id])
    if post is None:
        raise KeyError(f"No post {post_id}.")
    return post


def list_posts(status: str = "", since: float = 0, until: float = 0, limit: int = 100) -> list[dict[str, Any]]:
    return store.query(
        "SELECT * FROM posts WHERE (? = '' OR status = ?) AND COALESCE(scheduled_at, created_at) >= ? "
        "AND (? = 0 OR COALESCE(scheduled_at, created_at) <= ?) "
        "ORDER BY COALESCE(scheduled_at, created_at) LIMIT ?", [status, status, since, until, until, limit])


def approve_post(post_id: int, approver: str, scheduled_at: Optional[float] = None) -> dict[str, Any]:
    post = get_post(post_id)
    if post["status"] not in ("draft", "pending_approval"):
        raise ValueError(f"Post {post_id} is {post['status']} and cannot be approved.")
    store.update("posts", post_id, {"status": "scheduled", "approved_by": approver, "approved_at": time.time(),
                                    "scheduled_at": scheduled_at or post["scheduled_at"] or time.time(),
                                    "updated_at": time.time()})
    store.audit(approver, "post_approved", post_id=post_id)
    return get_post(post_id)


def cancel_post(post_id: int, actor: str) -> dict[str, Any]:
    post = get_post(post_id)
    if post["status"] in ("published", "publishing"):
        raise ValueError(f"Post {post_id} is {post['status']} and cannot be cancelled.")
    store.update("posts", post_id, {"status": "cancelled", "updated_at": time.time()})
    store.audit(actor, "post_cancelled", post_id=post_id)
    return get_post(post_id)


def published_last_24h(page_id: str) -> int:
    row = store.one("SELECT COUNT(*) AS n FROM posts WHERE page_id = ? AND status = 'published' AND published_at >= ?",
                    [page_id, time.time() - 86400])
    return int(row["n"]) if row else 0


def _urls(items: list[dict[str, Any]]) -> list[str]:
    urls = [media_lib.public_url(i) for i in items]
    if not all(urls):
        raise PublishBlocked("Media must be reachable at a public https URL: register it by URL, or set "
                             "meta_studio.media_public_base_url to where your local files are hosted.")
    return urls


def _wait_container(client: GraphClient, container_id: str, kind: str) -> None:
    deadline = time.time() + POLL_TIMEOUT_S[kind]
    while True:
        status = client.get(container_id, fields="status_code,status").get("status_code", "")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise GraphError(f"Instagram could not process the media ({status}).")
        if time.time() > deadline:
            raise GraphError("Timed out waiting for Instagram to process the media.")
        _sleep(POLL_INTERVAL_S)


def _publish_instagram(client: GraphClient, account: dict, post: dict, items: list[dict]) -> str:
    ig = account["ig_user_id"]
    quota = client.get(f"{ig}/content_publishing_limit", fields="quota_usage,config").get("data", [{}])[0]
    total = (quota.get("config") or {}).get("quota_total", 100)
    if quota.get("quota_usage", 0) >= total:
        raise RateLimited("Instagram's 24-hour publishing quota is used up.", RATE_LIMIT_RETRY_S)
    urls = _urls(items)
    key = lambda item, url: {"video_url" if item["kind"] == "video" else "image_url": url}  # noqa: E731
    kind = post["kind"]
    if kind == "carousel":
        children = [client.post(f"{ig}/media", is_carousel_item="true", **key(i, u))["id"] for i, u in zip(items, urls)]
        for child, item in zip(children, items):
            _wait_container(client, child, item["kind"])
        container = client.post(f"{ig}/media", media_type="CAROUSEL", children=",".join(children),
                                caption=post["caption"])["id"]
    else:
        params: dict[str, Any] = key(items[0], urls[0])
        if kind == "reel":
            params = {"media_type": "REELS", "video_url": urls[0], "caption": post["caption"], "share_to_feed": "true"}
        elif kind == "story":
            params["media_type"] = "STORIES"
        else:
            params["caption"] = post["caption"]
            if items[0]["kind"] == "video":  # Instagram publishes feed videos as Reels
                params = {"media_type": "REELS", "video_url": urls[0], "caption": post["caption"]}
        container = client.post(f"{ig}/media", **params)["id"]
    _wait_container(client, container, "video" if any(i["kind"] == "video" for i in items) else "image")
    return client.post(f"{ig}/media_publish", creation_id=container)["id"]


def _facebook_video_flow(client: GraphClient, page_id: str, edge: str, file_url: str, **finish: Any) -> dict:
    start = client.post(f"{page_id}/{edge}", upload_phase="start")
    client.upload_hosted_file(start["upload_url"], file_url)
    return client.post(f"{page_id}/{edge}", upload_phase="finish", video_id=start["video_id"], **finish)


def _publish_facebook(client: GraphClient, account: dict, post: dict, items: list[dict]) -> str:
    page, kind, caption = account["page_id"], post["kind"], post["caption"]
    urls = _urls(items) if items else []
    if kind == "reel":
        done = _facebook_video_flow(client, page, "video_reels", urls[0], video_state="PUBLISHED", description=caption)
        return str(done.get("post_id") or done.get("video_id", ""))
    if kind == "story":
        if items[0]["kind"] == "video":
            done = _facebook_video_flow(client, page, "video_stories", urls[0])
            return str(done.get("post_id") or done.get("video_id", ""))
        photo = client.post(f"{page}/photos", url=urls[0], published="false")["id"]
        return str(client.post(f"{page}/photo_stories", photo_id=photo).get("post_id", photo))
    if items and items[0]["kind"] == "video":
        return client.post(f"{page}/videos", file_url=urls[0], description=caption)["id"]
    if items:
        return client.post(f"{page}/photos", url=urls[0], caption=caption).get("post_id", "")
    params = {"message": caption, **({"link": post["link"]} if post["link"] else {})}
    return client.post(f"{page}/feed", **params)["id"]


def _permalink(client: GraphClient, platform: str, remote_id: str) -> str:
    if platform == "facebook":
        return f"https://www.facebook.com/{remote_id}" if remote_id else ""
    try:
        return client.get(remote_id, fields="permalink").get("permalink", "")
    except GraphError:
        return ""  # cosmetic only; the post itself is already live


def publish_post(post_id: int) -> dict[str, Any]:
    post = get_post(post_id)
    approved = post["origin"] == "human" or post["approved_by"] or config.settings()["post_approval"] != "required"
    if post["status"] != "scheduled" or not approved:
        raise PublishBlocked(f"Post {post_id} is {post['status']}"
                             f"{'' if approved else ' and has not been approved by a person'}.")
    if published_last_24h(post["page_id"]) >= int(config.settings()["max_publishes_per_day"]):
        raise PublishBlocked("Local daily publishing cap reached (meta_studio.max_publishes_per_day).")
    claimed = store.execute("UPDATE posts SET status='publishing', attempts=attempts+1, updated_at=? "
                            "WHERE id=? AND status='scheduled'", [time.time(), post_id])
    if not claimed:
        raise PublishBlocked(f"Post {post_id} is already being published.")
    account = accounts.get_account(post["page_id"])
    try:
        with accounts.page_client(post["page_id"]) as client:
            items = _items(post["media_ids"])
            publish = _publish_instagram if post["platform"] == "instagram" else _publish_facebook
            remote_id = publish(client, account, post, items)
            permalink = _permalink(client, post["platform"], remote_id)
    except RateLimited as exc:
        store.update("posts", post_id, {"status": "scheduled", "scheduled_at": time.time() + max(exc.retry_after, 60),
                                        "error": f"Rate limited: {exc}", "updated_at": time.time()})
        raise
    except (GraphError, PublishBlocked) as exc:
        store.update("posts", post_id, {"status": "failed", "error": str(exc), "updated_at": time.time()})
        store.audit("system", "post_failed", post_id=post_id, error=str(exc))
        raise
    store.update("posts", post_id, {"status": "published", "remote_id": remote_id, "permalink": permalink,
                                    "published_at": time.time(), "error": None, "updated_at": time.time()})
    store.audit("system", "post_published", post_id=post_id, remote_id=remote_id)
    return get_post(post_id)


def run_due(now: Optional[float] = None, limit: int = 5) -> dict[str, Any]:
    """Publish approved posts whose time has come; stops at the first rate limit."""
    now = time.time() if now is None else now
    due = store.query("SELECT id FROM posts WHERE status='scheduled' AND scheduled_at <= ? "
                      "ORDER BY scheduled_at LIMIT ?", [now, limit])
    report: dict[str, Any] = {"published": [], "failed": [], "blocked": [], "rate_limited": None}
    for row in due:
        try:
            report["published"].append(publish_post(row["id"])["id"])
        except RateLimited as exc:
            report["rate_limited"] = {"retry_after_s": int(exc.retry_after)}
            break
        except PublishBlocked as exc:
            report["blocked"].append({"id": row["id"], "reason": str(exc)})
        except GraphError as exc:
            report["failed"].append({"id": row["id"], "error": str(exc)})
    return report
