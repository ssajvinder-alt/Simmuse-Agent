"""Publishing contract: official flows, approval gate, idempotency, quotas, rate limits."""

from __future__ import annotations

import time

import pytest

from plugins.meta_studio import media, publisher, store
from plugins.meta_studio.graph import GraphError, RateLimited
from tests.plugins.conftest_meta_studio import meta  # noqa: F401  (fixture)
from tests.plugins.meta_studio_fakes import graph_error

IMG = "https://cdn.example.com/a.jpg"
VID = "https://cdn.example.com/a.mp4"


@pytest.fixture
def ig(meta):
    """Fake Instagram publishing endpoints: container polling goes IN_PROGRESS -> FINISHED."""
    state = {"polls": 0, "n": 0}

    def make_container(request, params):
        state["n"] += 1
        return {"id": f"C{state['n']}"}

    def poll(request, params):
        state["polls"] += 1
        return {"status_code": "IN_PROGRESS" if state["polls"] == 1 else "FINISHED"}

    meta.on("GET", r"IG1/content_publishing_limit", {"data": [{"quota_usage": 3, "config": {"quota_total": 100}}]})
    meta.on("POST", r"IG1/media", make_container)
    meta.on("GET", r"C\d+", poll)
    meta.on("POST", r"IG1/media_publish", {"id": "M1"})
    meta.on("GET", r"M1", {"permalink": "https://instagram.com/p/abc"})
    meta.state = state
    return meta


def _post(kind="post", platform="instagram", urls=(IMG,), **kw):
    ids = [media.add_media(url=u)["id"] for u in urls]
    return publisher.create_post(platform=platform, kind=kind, caption=kw.pop("caption", "hello #x"),
                                 media_ids=ids, scheduled_at=kw.pop("scheduled_at", time.time() - 5), **kw)


def test_instagram_image_goes_container_then_poll_then_publish(ig):
    post = publisher.publish_post(_post()["id"])
    assert post["status"] == "published" and post["remote_id"] == "M1"
    assert post["permalink"] == "https://instagram.com/p/abc"
    order = [p for m, p, _ in ig.calls if p.startswith("IG1/") or p.startswith("C")]
    assert order == ["IG1/content_publishing_limit", "IG1/media", "C1", "C1", "IG1/media_publish"]
    params = ig.last(r"IG1/media")
    assert params["image_url"] == IMG and params["caption"] == "hello #x"
    assert ig.last(r"IG1/media_publish")["creation_id"] == "C1"


def test_reel_and_story_use_their_media_types(ig):
    publisher.publish_post(_post("reel", urls=(VID,))["id"])
    assert ig.last(r"IG1/media")["media_type"] == "REELS" and ig.last(r"IG1/media")["video_url"] == VID
    publisher.publish_post(_post("story")["id"])
    assert ig.last(r"IG1/media")["media_type"] == "STORIES"


def test_carousel_builds_children_before_the_parent(ig):
    post = _post("carousel", urls=(IMG, "https://cdn.example.com/b.jpg"))
    publisher.publish_post(post["id"])
    creates = [p for m, path, p in ig.calls if m == "POST" and path == "IG1/media"]
    assert [c.get("is_carousel_item") for c in creates] == ["true", "true", None]
    assert creates[-1]["media_type"] == "CAROUSEL" and creates[-1]["children"] == "C1,C2"


def test_processing_error_marks_the_post_failed_and_never_publishes(ig):
    ig.routes[:] = [r for r in ig.routes if r[1].pattern != r"C\d+"]
    ig.on("GET", r"C\d+", {"status_code": "ERROR"})
    post = _post()
    with pytest.raises(GraphError):
        publisher.publish_post(post["id"])
    assert publisher.get_post(post["id"])["status"] == "failed"
    assert "IG1/media_publish" not in ig.paths("POST")


def test_agent_post_cannot_publish_until_a_person_approves(ig):
    post = _post(origin="agent")
    assert post["status"] == "pending_approval"
    with pytest.raises(publisher.PublishBlocked):
        publisher.publish_post(post["id"])
    assert publisher.run_due()["published"] == []
    assert not any(p.startswith("IG1/media") for p in ig.paths("POST"))
    publisher.approve_post(post["id"], "desktop-user")
    assert publisher.run_due()["published"] == [post["id"]]


def test_approval_can_be_switched_off_in_config(ig, meta):
    from hermes_constants import get_hermes_home
    (get_hermes_home() / "config.yaml").write_text("meta_studio:\n  post_approval: 'off'\n")
    assert _post(origin="agent")["status"] == "scheduled"


def test_a_post_publishes_exactly_once_even_if_run_twice(ig):
    post = _post()
    publisher.run_due()
    publisher.run_due()
    assert ig.paths("POST").count("IG1/media_publish") == 1
    assert publisher.get_post(post["id"])["attempts"] == 1


def test_future_posts_are_not_published_early(ig):
    post = _post(scheduled_at=time.time() + 3600)
    assert publisher.run_due()["published"] == []
    assert publisher.get_post(post["id"])["status"] == "scheduled"


def test_rate_limit_reschedules_and_stops_the_batch(ig):
    ig.routes[:] = [r for r in ig.routes if r[1].pattern != r"IG1/media"]
    ig.on("POST", r"IG1/media", graph_error(4, "limit"), status=400)
    first, second = _post()["id"], _post()["id"]
    report = publisher.run_due()
    assert report["rate_limited"]["retry_after_s"] > 0 and report["published"] == []
    again = publisher.get_post(first)
    assert again["status"] == "scheduled" and again["scheduled_at"] > time.time()
    assert publisher.get_post(second)["status"] == "scheduled"
    n = len(ig.calls)
    publisher.run_due(now=time.time() + 10_000)
    assert len(ig.calls) == n  # cooldown: nothing reaches Meta


def test_instagram_quota_exhausted_is_treated_as_rate_limit(ig):
    ig.routes[:] = [r for r in ig.routes if "content_publishing_limit" not in r[1].pattern]
    ig.on("GET", r"IG1/content_publishing_limit", {"data": [{"quota_usage": 100, "config": {"quota_total": 100}}]})
    post = _post()
    with pytest.raises(RateLimited):
        publisher.publish_post(post["id"])
    assert "IG1/media" not in ig.paths("POST")


def test_local_daily_cap_blocks_without_calling_meta(ig):
    from hermes_constants import get_hermes_home
    (get_hermes_home() / "config.yaml").write_text("meta_studio:\n  max_publishes_per_day: 1\n")
    publisher.publish_post(_post()["id"])
    n = len(ig.calls)
    with pytest.raises(publisher.PublishBlocked, match="daily"):
        publisher.publish_post(_post()["id"])
    assert len(ig.calls) == n


def test_local_only_media_is_refused_without_a_public_url(ig, tmp_path):
    f = tmp_path / "pic.jpg"
    f.write_bytes(b"\xff\xd8\xff" + b"0" * 100)
    item = media.add_media(path=str(f))
    post = publisher.create_post(platform="instagram", kind="post", media_ids=[item["id"]], scheduled_at=time.time() - 1)
    with pytest.raises(publisher.PublishBlocked, match="public https"):
        publisher.publish_post(post["id"])
    assert "IG1/media" not in ig.paths("POST")


def test_local_media_uses_the_configured_public_base(ig, tmp_path):
    from hermes_constants import get_hermes_home
    (get_hermes_home() / "config.yaml").write_text("meta_studio:\n  media_public_base_url: https://files.example.com/m\n")
    f = tmp_path / "pic.jpg"
    f.write_bytes(b"\xff\xd8\xff" + b"0" * 100)
    item = media.add_media(path=str(f))
    publisher.publish_post(publisher.create_post(platform="instagram", kind="post", media_ids=[item["id"]],
                                                 scheduled_at=time.time() - 1)["id"])
    assert ig.last(r"IG1/media")["image_url"] == f"https://files.example.com/m/{item['filename']}"


@pytest.mark.parametrize("kwargs,match", [
    (dict(platform="instagram", kind="reel", urls=(IMG,)), "video"),
    (dict(platform="instagram", kind="post", urls=()), "media item"),
    (dict(platform="instagram", kind="carousel", urls=(IMG,)), "2-10"),
    (dict(platform="instagram", kind="post", caption="#a " * 31), "hashtags"),
    (dict(platform="facebook", kind="carousel", urls=(IMG,)), "carousel"),
    (dict(platform="tiktok", kind="post"), "platform"),
])
def test_invalid_posts_are_rejected_before_anything_is_stored(ig, kwargs, match):
    with pytest.raises(ValueError, match=match):
        _post(**kwargs)
    assert store.query("SELECT id FROM posts") == []


def test_facebook_text_link_post_uses_the_feed_edge(meta):
    meta.on("POST", r"P1/feed", {"id": "P1_99"})
    post = publisher.create_post(platform="facebook", kind="post", caption="News", link="https://example.com",
                                 scheduled_at=time.time() - 1)
    done = publisher.publish_post(post["id"])
    assert done["remote_id"] == "P1_99" and done["permalink"].endswith("P1_99")
    sent = meta.last(r"P1/feed")
    assert (sent["message"], sent["link"]) == ("News", "https://example.com")


def test_facebook_reel_runs_start_upload_finish(meta):
    meta.on("POST", r"P1/video_reels", lambda r, p: {"video_id": "V1", "upload_url": "https://rupload.facebook.com/v/V1"}
            if p.get("upload_phase") == "start" else {"success": True, "post_id": "P1_7"})
    meta.on("POST", r"v/V1", {"success": True})
    post = _post("reel", platform="facebook", urls=(VID,))
    assert publisher.publish_post(post["id"])["remote_id"] == "P1_7"
    upload = meta.requests[[p for _, p, _ in meta.calls].index("v/V1")]
    assert upload.headers["file_url"] == VID and upload.headers["authorization"].startswith("OAuth ")
    assert meta.last(r"P1/video_reels")["video_state"] == "PUBLISHED"
