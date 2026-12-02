"""Inbox contract: nothing is sent without a person approving that exact text."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone

import pytest

from plugins.meta_studio import inbox, store, tools
from tests.plugins.conftest_meta_studio import meta  # noqa: F401  (fixture)

NOW = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")


@pytest.fixture
def synced(meta):
    meta.on("GET", r"P1/feed", {"data": [{"id": "P1_1", "comments": {"data": [
        {"id": "FC1", "message": "Love it", "from": {"id": "U1", "name": "Ana"}, "created_time": NOW},
        {"id": "FC2", "message": "our own reply", "from": {"id": "P1", "name": "Acme"}, "created_time": NOW}]}}]})
    meta.on("GET", r"IG1/media", {"data": [{"id": "IM1", "comments_count": 1}, {"id": "IM2", "comments_count": 0}]})
    meta.on("GET", r"IM1/comments", {"data": [{"id": "IC1", "text": "Price?", "username": "bob",
                                               "from": {"id": "IU1"}, "timestamp": NOW}]})
    meta.on("GET", r"P1/conversations", lambda r, p: {"data": [{"id": "T1", "messages": {"data": [
        {"id": "DM1", "message": "Hi, open today?", "from": {"id": "U2", "name": "Cy"}, "created_time": NOW},
        {"id": "DM0", "message": "Yes!", "from": {"id": "P1"}, "created_time": NOW}]}}]}
        if p["platform"] == "messenger" else {"data": []})
    meta.on("POST", r"IC1/replies", {"id": "R-ig"})
    meta.on("POST", r"FC1/comments", {"id": "R-fb"})
    meta.on("POST", r"P1/messages", {"message_id": "R-dm"})
    inbox.sync()
    return meta


def _item(remote_id):
    return store.one("SELECT * FROM inbox WHERE remote_id = ?", [remote_id])


def test_sync_stores_comments_and_dms_but_not_our_own_messages(synced):
    assert {r["remote_id"] for r in store.query("SELECT remote_id FROM inbox")} == {"FC1", "IC1", "DM1"}
    assert _item("DM1")["thread_id"] == "T1" and _item("IC1")["platform"] == "instagram"


def test_sync_is_idempotent_and_read_only(synced):
    before = len(store.query("SELECT id FROM inbox"))
    assert inbox.sync() == {"facebook_comments": 0, "instagram_comments": 0, "dms": 0}
    assert len(store.query("SELECT id FROM inbox")) == before
    assert all(m == "GET" for m in synced.paths() and [c[0] for c in synced.calls])


def test_a_draft_sends_nothing(synced):
    n = len(synced.calls)
    reply = inbox.draft_reply(_item("FC1")["id"], "Thank you!")
    assert reply["status"] == "pending_approval" and len(synced.calls) == n


def test_unapproved_reply_cannot_be_sent(synced):
    reply = inbox.draft_reply(_item("FC1")["id"], "Thank you!")
    with pytest.raises(inbox.ReplyBlocked, match="not been approved"):
        inbox.send_reply(reply["id"])
    assert "FC1/comments" not in synced.paths("POST")


@pytest.mark.parametrize("remote_id,endpoint,field", [
    ("FC1", "FC1/comments", "message"), ("IC1", "IC1/replies", "message"), ("DM1", "P1/messages", "message")])
def test_approved_reply_goes_to_the_right_endpoint(synced, remote_id, endpoint, field):
    reply = inbox.draft_reply(_item(remote_id)["id"], "Thanks, see you soon")
    inbox.approve_reply(reply["id"], "desktop-user")
    sent = inbox.send_reply(reply["id"])
    assert sent["status"] == "sent" and _item(remote_id)["status"] == "replied"
    body = synced.last(endpoint)
    assert "Thanks, see you soon" in body[field]
    if remote_id == "DM1":
        assert json.loads(body["recipient"]) == {"id": "U2"} and body["messaging_type"] == "RESPONSE"


def test_the_approved_text_is_what_gets_sent_when_the_person_edits_it(synced):
    reply = inbox.draft_reply(_item("FC1")["id"], "agent wording")
    inbox.approve_reply(reply["id"], "desktop-user", text="human wording")
    inbox.send_reply(reply["id"])
    assert synced.last("FC1/comments")["message"] == "human wording"


def test_text_tampered_after_approval_is_refused(synced):
    reply = inbox.draft_reply(_item("FC1")["id"], "fine")
    inbox.approve_reply(reply["id"], "desktop-user")
    store.update("replies", reply["id"], {"text": "something else entirely"})
    with pytest.raises(inbox.ReplyBlocked, match="changed after approval"):
        inbox.send_reply(reply["id"])


def test_a_reply_is_sent_at_most_once(synced):
    reply = inbox.draft_reply(_item("FC1")["id"], "once")
    inbox.approve_reply(reply["id"], "desktop-user")
    inbox.send_reply(reply["id"])
    with pytest.raises(inbox.ReplyBlocked):
        inbox.send_reply(reply["id"])
    assert synced.paths("POST").count("FC1/comments") == 1


def test_dm_outside_the_messaging_window_is_refused(synced):
    store.update("inbox", _item("DM1")["id"], {"created_time": time.time() - 25 * 3600})
    reply = inbox.draft_reply(_item("DM1")["id"], "Sorry for the delay")
    inbox.approve_reply(reply["id"], "desktop-user")
    with pytest.raises(inbox.ReplyBlocked, match="messaging window"):
        inbox.send_reply(reply["id"])
    assert "P1/messages" not in synced.paths("POST")


def test_identical_text_to_many_people_is_refused(synced):
    for n in range(3):
        row = store.insert("inbox", {"page_id": "P1", "platform": "facebook", "kind": "comment",
                                     "remote_id": f"X{n}", "author_id": f"UX{n}", "text": "hi", "created_time": time.time()})
        synced.on("POST", rf"X{n}/comments", {"id": f"r{n}"})
        reply = inbox.draft_reply(row, "Check out our sale!")
        inbox.approve_reply(reply["id"], "desktop-user")
        inbox.send_reply(reply["id"])
    spam = inbox.draft_reply(_item("FC1")["id"], "Check out our sale!")
    inbox.approve_reply(spam["id"], "desktop-user")
    with pytest.raises(inbox.ReplyBlocked, match="personalise"):
        inbox.send_reply(spam["id"])


def test_hourly_reply_cap(synced):
    from hermes_constants import get_hermes_home
    (get_hermes_home() / "config.yaml").write_text("meta_studio:\n  max_replies_per_hour: 1\n")
    first = inbox.draft_reply(_item("FC1")["id"], "one")
    inbox.approve_reply(first["id"], "desktop-user")
    inbox.send_reply(first["id"])
    second = inbox.draft_reply(_item("IC1")["id"], "two")
    inbox.approve_reply(second["id"], "desktop-user")
    with pytest.raises(inbox.ReplyBlocked, match="Hourly"):
        inbox.send_reply(second["id"])


def test_a_new_draft_supersedes_the_old_one(synced):
    old = inbox.draft_reply(_item("FC1")["id"], "v1")
    new = inbox.draft_reply(_item("FC1")["id"], "v2")
    assert inbox.get_reply(old["id"])["status"] == "rejected"
    assert [r["id"] for r in inbox.list_replies("pending_approval")] == [new["id"]]


def test_model_tools_can_draft_but_have_no_way_to_approve_or_send(synced):
    schema = {name: s for name, s, _ in tools.TOOLS}["meta_studio_inbox"]
    actions = schema["parameters"]["properties"]["action"]["enum"]
    assert not {"approve", "send", "send_reply", "approve_reply"} & set(actions)
    out = json.loads(tools.HANDLERS["meta_studio_inbox"](
        {"action": "draft_reply", "inbox_id": _item("FC1")["id"], "text": "hi"}))
    assert out["success"] and out["reply"]["status"] == "pending_approval"
    bad = json.loads(tools.HANDLERS["meta_studio_inbox"]({"action": "send", "inbox_id": 1}))
    assert bad["success"] is False
    assert "FC1/comments" not in synced.paths("POST")
