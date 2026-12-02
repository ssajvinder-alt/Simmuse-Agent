"""REST contract used by the desktop page: the only door to approving and sending."""

from __future__ import annotations

import importlib.util
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from plugins.meta_studio import inbox, media, publisher, store
from tests.plugins.conftest_meta_studio import meta  # noqa: F401  (fixture)
from tests.plugins.meta_studio_fakes import graph_error


@pytest.fixture
def client(meta):
    path = Path(__file__).parents[2] / "plugins" / "meta_studio" / "dashboard" / "plugin_api.py"
    spec = importlib.util.spec_from_file_location("meta_studio_plugin_api", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    app = FastAPI()
    app.include_router(module.router, prefix="/api/plugins/meta_studio")
    c = TestClient(app)
    c.base = "/api/plugins/meta_studio"
    c.meta = meta
    return c


def test_status_never_returns_credentials(client):
    body = client.get(f"{client.base}/status").json()
    assert body["connected"] and body["app_configured"]
    raw = client.get(f"{client.base}/status").text
    assert "user-token-1" not in raw and "secret-1" not in raw and "page-token-1" not in raw


def test_person_approves_an_agent_post_over_the_api_then_it_publishes(client):
    m = client.meta
    m.on("POST", r"P1/feed", {"id": "P1_5"})
    post = publisher.create_post(platform="facebook", kind="post", caption="hi", origin="agent",
                                 scheduled_at=time.time() - 1)
    assert client.post(f"{client.base}/posts/{post['id']}/publish").status_code == 409
    assert client.post(f"{client.base}/posts/{post['id']}/approve", json={}).json()["post"]["status"] == "scheduled"
    done = client.post(f"{client.base}/posts/{post['id']}/publish").json()["post"]
    assert done["status"] == "published"


def test_approve_and_send_uses_the_edited_text(client):
    m = client.meta
    m.on("POST", r"C9/comments", {"id": "r"})
    row = store.insert("inbox", {"page_id": "P1", "platform": "facebook", "kind": "comment", "remote_id": "C9",
                                 "author_id": "U9", "text": "hello", "created_time": time.time()})
    reply = inbox.draft_reply(row, "agent text")
    out = client.post(f"{client.base}/replies/{reply['id']}/approve-and-send", json={"text": "edited text"})
    assert out.status_code == 200 and out.json()["reply"]["status"] == "sent"
    assert m.last(r"C9/comments")["message"] == "edited text"


def test_rate_limit_maps_to_429_with_retry_after(client):
    client.meta.on("POST", r"P1/feed", graph_error(4, "slow down"), status=400)
    post = publisher.create_post(platform="facebook", kind="post", caption="hi", scheduled_at=time.time() - 1)
    r = client.post(f"{client.base}/posts/{post['id']}/publish")
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


def test_blocked_and_missing_items_have_distinct_statuses(client):
    assert client.post(f"{client.base}/replies/999/reject").status_code == 404
    assert client.post(f"{client.base}/posts", json={"platform": "instagram", "kind": "reel"}).status_code == 400


def test_media_roundtrip(client):
    r = client.post(f"{client.base}/media", json={"url": "https://example.com/v.mp4", "tags": ["reel"]})
    assert r.json()["media"]["kind"] == "video"
    assert len(client.get(f"{client.base}/media").json()["media"]) == 1
    assert client.delete(f"{client.base}/media/{r.json()['media']['id']}").json() == {"ok": True}
    assert media.list_media() == []
