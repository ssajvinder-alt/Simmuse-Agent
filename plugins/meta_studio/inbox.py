"""Comment and DM inbox. Nothing is ever sent without a person approving that exact text.

The agent can sync and *draft* replies. Approving and sending are separate functions reachable only
from the desktop/dashboard API (``plugin_api.py``), never from a model tool. Sending re-checks the
approved text hash, Meta's messaging window, an hourly cap and a spam guard (the same text sent to
many different people is refused).
"""

from __future__ import annotations

import hashlib
import time
from datetime import datetime
from typing import Any, Optional

from plugins.meta_studio import accounts, config, store
from plugins.meta_studio.graph import GraphClient

REPLY_MAX_CHARS = 1000
SPAM_RECIPIENT_LIMIT = 3


class ReplyBlocked(Exception):
    """A local policy gate refused to send."""


def _epoch(value: Optional[str]) -> float:
    if not value:
        return time.time()
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except ValueError:
        return time.time()


def _upsert(page_id: str, platform: str, kind: str, remote_id: str, **fields: Any) -> bool:
    if store.one("SELECT id FROM inbox WHERE remote_id = ?", [remote_id]):
        return False
    store.insert("inbox", {"page_id": page_id, "platform": platform, "kind": kind, "remote_id": remote_id, **fields})
    return True


def _sync_ig_comments(client: GraphClient, account: dict, media_limit: int) -> int:
    added = 0
    for media in client.paged(f"{account['ig_user_id']}/media", fields="id,comments_count", limit=media_limit):
        if not media.get("comments_count"):
            continue
        for c in client.paged(f"{media['id']}/comments", fields="id,text,username,timestamp,from", limit=50):
            if (c.get("from") or {}).get("id") == account["ig_user_id"]:
                continue
            added += _upsert(account["page_id"], "instagram", "comment", c["id"], parent_ref=media["id"],
                             author_id=(c.get("from") or {}).get("id", ""), author_name=c.get("username", ""),
                             text=c.get("text", ""), created_time=_epoch(c.get("timestamp")))
    return added


def _sync_fb_comments(client: GraphClient, account: dict, media_limit: int) -> int:
    added = 0
    fields = "id,comments.limit(25){id,message,from,created_time}"
    for post in client.paged(f"{account['page_id']}/feed", fields=fields, limit=media_limit):
        for c in (post.get("comments") or {}).get("data", []):
            if (c.get("from") or {}).get("id") == account["page_id"]:
                continue
            added += _upsert(account["page_id"], "facebook", "comment", c["id"], parent_ref=post["id"],
                             author_id=(c.get("from") or {}).get("id", ""),
                             author_name=(c.get("from") or {}).get("name", ""), text=c.get("message", ""),
                             created_time=_epoch(c.get("created_time")))
    return added


def _sync_dms(client: GraphClient, account: dict, channel: str) -> int:
    own = {account["page_id"], account.get("ig_user_id")}
    platform = "instagram" if channel == "instagram" else "facebook"
    added = 0
    fields = "id,messages.limit(10){id,message,from,created_time}"
    for conv in client.paged(f"{account['page_id']}/conversations", platform=channel, fields=fields, limit=25):
        for m in (conv.get("messages") or {}).get("data", []):
            sender = m.get("from") or {}
            if sender.get("id") in own or not m.get("message"):
                continue
            added += _upsert(account["page_id"], platform, "dm", m["id"], thread_id=conv["id"],
                             author_id=sender.get("id", ""), author_name=sender.get("name") or sender.get("username", ""),
                             text=m["message"], created_time=_epoch(m.get("created_time")))
    return added


def sync(page_id: str = "", media_limit: int = 10) -> dict[str, int]:
    """Pull recent comments and DMs (read-only). ``media_limit`` bounds API calls per sync."""
    account = accounts.resolve_account(page_id)
    added = {"facebook_comments": 0, "instagram_comments": 0, "dms": 0}
    with accounts.page_client(account["page_id"]) as client:
        added["facebook_comments"] = _sync_fb_comments(client, account, media_limit)
        added["dms"] += _sync_dms(client, account, "messenger")
        if account.get("ig_user_id"):
            added["instagram_comments"] = _sync_ig_comments(client, account, media_limit)
            added["dms"] += _sync_dms(client, account, "instagram")
    return added


def list_inbox(status: str = "", kind: str = "", limit: int = 100) -> list[dict[str, Any]]:
    items = store.query("SELECT * FROM inbox WHERE (? = '' OR status = ?) AND (? = '' OR kind = ?) "
                        "ORDER BY created_time DESC LIMIT ?", [status, status, kind, kind, limit])
    for item in items:
        item["pending_reply"] = store.one(
            "SELECT * FROM replies WHERE inbox_id = ? AND status IN ('pending_approval','approved') "
            "ORDER BY id DESC", [item["id"]])
    return items


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def draft_reply(inbox_id: int, text: str, origin: str = "agent") -> dict[str, Any]:
    text = text.strip()
    if not text or len(text) > REPLY_MAX_CHARS:
        raise ValueError(f"A reply needs 1-{REPLY_MAX_CHARS} characters.")
    if store.one("SELECT id FROM inbox WHERE id = ?", [inbox_id]) is None:
        raise KeyError(f"No inbox item {inbox_id}.")
    store.execute("UPDATE replies SET status='rejected' WHERE inbox_id = ? AND status IN "
                  "('pending_approval','approved')", [inbox_id])
    reply_id = store.insert("replies", {"inbox_id": inbox_id, "text": text, "text_sha": _sha(text),
                                        "status": "pending_approval", "origin": origin, "created_at": time.time()})
    store.audit(origin, "reply_drafted", reply_id=reply_id, inbox_id=inbox_id)
    return get_reply(reply_id)


def get_reply(reply_id: int) -> dict[str, Any]:
    reply = store.one("SELECT * FROM replies WHERE id = ?", [reply_id])
    if reply is None:
        raise KeyError(f"No reply {reply_id}.")
    return reply


def list_replies(status: str = "pending_approval") -> list[dict[str, Any]]:
    return store.query("SELECT r.*, i.author_name, i.text AS original_text, i.kind, i.platform FROM replies r "
                       "JOIN inbox i ON i.id = r.inbox_id WHERE (? = '' OR r.status = ?) ORDER BY r.id DESC",
                       [status, status])


def approve_reply(reply_id: int, approver: str, text: Optional[str] = None) -> dict[str, Any]:
    reply = get_reply(reply_id)
    if reply["status"] != "pending_approval":
        raise ValueError(f"Reply {reply_id} is {reply['status']}.")
    final = (text if text is not None else reply["text"]).strip()
    if not final or len(final) > REPLY_MAX_CHARS:
        raise ValueError(f"A reply needs 1-{REPLY_MAX_CHARS} characters.")
    store.update("replies", reply_id, {"text": final, "text_sha": _sha(final), "status": "approved",
                                       "approved_by": approver, "approved_at": time.time()})
    store.audit(approver, "reply_approved", reply_id=reply_id)
    return get_reply(reply_id)


def reject_reply(reply_id: int, actor: str) -> dict[str, Any]:
    if get_reply(reply_id)["status"] not in ("pending_approval", "approved"):
        raise ValueError(f"Reply {reply_id} was already sent or closed.")
    store.update("replies", reply_id, {"status": "rejected"})
    store.audit(actor, "reply_rejected", reply_id=reply_id)
    return get_reply(reply_id)


def _guard(reply: dict[str, Any], item: dict[str, Any]) -> None:
    cfg, now = config.settings(), time.time()
    if reply["status"] != "approved" or not reply["approved_by"]:
        raise ReplyBlocked("Reply has not been approved by a person.")
    if _sha(reply["text"]) != reply["text_sha"]:
        raise ReplyBlocked("Reply text changed after approval; approve it again.")
    sent = store.one("SELECT COUNT(*) AS n FROM replies WHERE status='sent' AND sent_at >= ?", [now - 3600])["n"]
    if sent >= int(cfg["max_replies_per_hour"]):
        raise ReplyBlocked("Hourly reply cap reached (meta_studio.max_replies_per_hour).")
    same = store.one("SELECT COUNT(DISTINCT i.author_id) AS n FROM replies r JOIN inbox i ON i.id = r.inbox_id "
                     "WHERE r.status='sent' AND r.text_sha = ? AND r.sent_at >= ?", [reply["text_sha"], now - 86400])["n"]
    if same >= SPAM_RECIPIENT_LIMIT:
        raise ReplyBlocked("The same text was already sent to several people today; personalise it.")
    if item["kind"] == "dm":
        last = store.one("SELECT MAX(created_time) AS t FROM inbox WHERE kind='dm' AND thread_id = ? AND author_id = ?",
                         [item["thread_id"], item["author_id"]])["t"] or 0
        if now - last > float(cfg["dm_window_hours"]) * 3600:
            raise ReplyBlocked("Outside Meta's messaging window: the person last wrote more than "
                               f"{cfg['dm_window_hours']}h ago, so a reply cannot be sent.")


def send_reply(reply_id: int) -> dict[str, Any]:
    reply = get_reply(reply_id)
    item = store.one("SELECT * FROM inbox WHERE id = ?", [reply["inbox_id"]])
    _guard(reply, item)
    claimed = store.execute("UPDATE replies SET status='sending' WHERE id=? AND status='approved'", [reply_id])
    if not claimed:
        raise ReplyBlocked("Reply is already being sent.")
    try:
        with accounts.page_client(item["page_id"]) as client:
            if item["kind"] == "dm":
                sent = client.post(f"{item['page_id']}/messages", recipient={"id": item["author_id"]},
                                   message={"text": reply["text"]}, messaging_type="RESPONSE")
            elif item["platform"] == "instagram":
                sent = client.post(f"{item['remote_id']}/replies", message=reply["text"])
            else:
                sent = client.post(f"{item['remote_id']}/comments", message=reply["text"])
    except Exception as exc:
        store.update("replies", reply_id, {"status": "failed", "error": str(exc)})
        raise
    store.update("replies", reply_id, {"status": "sent", "sent_at": time.time(),
                                       "remote_id": sent.get("id") or sent.get("message_id", "")})
    store.update("inbox", item["id"], {"status": "replied"})
    store.audit(reply["approved_by"], "reply_sent", reply_id=reply_id)
    return get_reply(reply_id)
