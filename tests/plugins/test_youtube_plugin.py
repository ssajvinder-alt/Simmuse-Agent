"""Behaviour contracts for the youtube plugin, with Google mocked at the HTTP layer.

A fake Google (``httpx.MockTransport``) stands in for accounts.google.com, the YouTube Data API,
the resumable-upload endpoint and the Analytics API. No real credentials or network are used.
"""

from __future__ import annotations

import base64
import hashlib
import json
import sys
import urllib.request
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from plugins.youtube import auth, client, service, tools, transport, upload


class FakeGoogle:
    """Routes requests by (method, path); records every call for assertions."""

    def __init__(self):
        self.calls: list[httpx.Request] = []
        self.routes: dict[tuple[str, str], object] = {}
        self.token_requests: list[dict[str, str]] = []
        self.refresh_token_value = "rt-1"
        self.access_counter = 0
        self.reject_next_bearer = False

    def on(self, method: str, path: str, response):
        self.routes[(method, path)] = response

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        if request.url.host == "oauth2.googleapis.com" and request.url.path == "/token":
            return self._token(request)
        if request.url.host == "oauth2.googleapis.com" and request.url.path == "/revoke":
            return httpx.Response(200)
        if request.headers.get("Authorization") != f"Bearer at-{self.access_counter}" or self.reject_next_bearer:
            self.reject_next_bearer = False
            return httpx.Response(401, json={"error": {"code": 401, "message": "Invalid Credentials"}})
        handler = self.routes.get((request.method, request.url.path))
        if handler is None:
            return httpx.Response(404, json={"error": {"code": 404, "message": f"no route {request.method} {request.url.path}"}})
        if isinstance(handler, httpx.Response):
            return handler
        return handler(request) if callable(handler) else httpx.Response(200, json=handler)

    def _token(self, request: httpx.Request) -> httpx.Response:
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        self.token_requests.append(form)
        if form["grant_type"] == "refresh_token" and form["refresh_token"] != self.refresh_token_value:
            return httpx.Response(400, json={"error": "invalid_grant", "error_description": "Token has been revoked."})
        self.access_counter += 1
        body = {"access_token": f"at-{self.access_counter}", "expires_in": 3600}
        if form["grant_type"] == "authorization_code":
            body["refresh_token"] = self.refresh_token_value
        return httpx.Response(200, json=body)

    def paths(self) -> list[str]:
        return [f"{r.method} {r.url.path}" for r in self.calls if r.url.host != "oauth2.googleapis.com"]


@pytest.fixture
def google(monkeypatch, tmp_path):
    home = tmp_path / ".hermes"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))
    fake = FakeGoogle()
    monkeypatch.setattr(transport, "_TRANSPORT", httpx.MockTransport(fake))
    monkeypatch.setattr(auth, "_ACCESS", {})
    monkeypatch.delenv(auth.ENV_REFRESH_TOKEN, raising=False)
    monkeypatch.delenv(auth.ENV_CLIENT_SECRET, raising=False)
    return fake


@pytest.fixture
def connected(google, monkeypatch):
    auth.save_client("client-id.apps.example", "client-secret")
    monkeypatch.setenv(auth.ENV_REFRESH_TOKEN, google.refresh_token_value)
    return google


# ── OAuth ────────────────────────────────────────────────────────────────────

def test_login_uses_pkce_and_stores_refresh_token_in_env_only(google):
    auth.save_client("client-id.apps.example", "client-secret")
    assert auth.is_configured() and not auth.is_connected()

    started = auth.begin_login()
    q = parse_qs(urlparse(started["auth_url"]).query)
    assert q["code_challenge_method"] == ["S256"] and q["client_id"] == ["client-id.apps.example"]
    assert q["access_type"] == ["offline"] and q["state"] == [started["state"]]
    assert urlparse(started["redirect_uri"]).hostname == "127.0.0.1"

    # The browser would hit the loopback redirect; do exactly that over real localhost HTTP.
    cb = f"{started['redirect_uri']}?code=the-code&state={started['state']}"
    urllib.request.urlopen(cb, timeout=5).read()

    exchange = next(t for t in google.token_requests if t["grant_type"] == "authorization_code")
    digest = base64.urlsafe_b64encode(hashlib.sha256(exchange["code_verifier"].encode()).digest()).rstrip(b"=").decode()
    assert digest == q["code_challenge"][0]  # the verifier sent matches the challenge in the URL
    assert exchange["code"] == "the-code" and exchange["redirect_uri"] == started["redirect_uri"]
    assert auth.login_status(started["state"])["status"] == "done"

    from hermes_constants import get_hermes_home
    env_text = (get_hermes_home() / ".env").read_text()
    assert "YOUTUBE_REFRESH_TOKEN" in env_text and "rt-1" in env_text
    assert "rt-1" not in "".join(p.read_text() for p in get_hermes_home().rglob("*.yaml"))
    assert auth.is_connected()


def test_callback_with_wrong_state_never_exchanges_the_code(google):
    auth.save_client("cid", "secret")
    started = auth.begin_login()
    urllib.request.urlopen(f"{started['redirect_uri']}?code=x&state=forged", timeout=5).read()
    assert not google.token_requests
    assert auth.login_status(started["state"])["status"] == "error"
    assert not auth.refresh_token()


def test_access_token_is_cached_and_refreshed_on_rejection(connected):
    first = auth.access_token()
    assert auth.access_token() == first
    assert len(connected.token_requests) == 1

    connected.on("GET", "/youtube/v3/channels", {"items": [{"id": "UC1", "snippet": {"title": "T"}, "statistics": {}}]})
    # Google invalidates the token server-side: one 401, one forced refresh, one retry.
    connected.access_counter += 1
    assert client.get_channel()["id"] == "UC1"
    assert len(connected.token_requests) == 2


def test_revoked_grant_forgets_the_refresh_token_and_asks_to_reauth(connected):
    connected.refresh_token_value = "different"
    with pytest.raises(auth.YouTubeAuthError) as exc:
        auth.access_token()
    assert exc.value.reauth
    assert not auth.refresh_token()


def test_disconnect_revokes_and_clears(connected):
    auth.access_token()
    auth.disconnect()
    assert any(r.url.path == "/revoke" for r in connected.calls)
    assert not auth.is_connected()


# ── Data / Analytics API ─────────────────────────────────────────────────────

def test_list_videos_pages_through_the_uploads_playlist_not_search(connected):
    connected.on("GET", "/youtube/v3/channels", {"items": [{"id": "UC1", "snippet": {}, "statistics": {},
                 "contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]})
    connected.on("GET", "/youtube/v3/playlistItems", {"items": [{"contentDetails": {"videoId": "v1"}}],
                 "nextPageToken": "NEXT", "pageInfo": {"totalResults": 9}})
    connected.on("GET", "/youtube/v3/videos", {"items": [{"id": "v1", "snippet": {"title": "One", "tags": ["a"]},
                 "status": {"privacyStatus": "private", "publishAt": "2027-01-01T00:00:00Z"}, "statistics": {"viewCount": "7"}}]})
    out = client.list_videos()
    assert out["next_page_token"] == "NEXT" and out["total"] == 9
    assert out["videos"][0]["stats"] == {"viewCount": 7} and out["videos"][0]["publish_at"] == "2027-01-01T00:00:00Z"
    assert not any("search" in p for p in connected.paths())


def test_update_video_changes_only_given_fields_and_schedules_as_private(connected):
    sent = {}
    connected.on("GET", "/youtube/v3/videos", {"items": [{"id": "v1", "snippet": {
        "title": "Old", "description": "keep me", "categoryId": "27", "tags": ["x"], "thumbnails": {"default": {}}},
        "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}]})

    def put(request):
        sent.update(json.loads(request.content), part=request.url.params["part"])
        return httpx.Response(200, json={"id": "v1", **sent})

    connected.on("PUT", "/youtube/v3/videos", put)
    client.update_video("v1", title="New", publish_at="2027-02-01T15:00:00Z")
    assert sent["snippet"] == {"title": "New", "description": "keep me", "categoryId": "27", "tags": ["x"]}
    assert sent["status"]["privacyStatus"] == "private" and sent["status"]["publishAt"] == "2027-02-01T15:00:00Z"
    assert sent["part"] == "snippet,status"
    with pytest.raises(ValueError):
        client.update_video("v1", privacy_status="public", publish_at="2027-02-01T15:00:00Z")


def test_thumbnail_limits_enforced_before_any_request(connected):
    with pytest.raises(ValueError):
        client.set_thumbnail("v1", b"x" * (client.THUMBNAIL_MAX_BYTES + 1), "image/png")
    with pytest.raises(ValueError):
        client.set_thumbnail("v1", b"x", "application/pdf")
    assert not connected.paths()


def test_analytics_returns_named_records(connected):
    seen = {}

    def report(request):
        seen.update(request.url.params)
        return httpx.Response(200, json={"columnHeaders": [{"name": "day"}, {"name": "views"}], "rows": [["2026-11-01", 5]]})

    connected.on("GET", "/v2/reports", report)
    out = client.query_analytics("2026-11-01", "2026-11-30", metrics="views", dimensions="day")
    assert seen["ids"] == "channel==MINE" and seen["dimensions"] == "day"
    assert out["records"] == [{"day": "2026-11-01", "views": 5}]


def test_api_errors_carry_reason_and_status(connected):
    connected.on("GET", "/youtube/v3/channels", httpx.Response(403, json={"error": {
        "code": 403, "message": "quota", "errors": [{"reason": "quotaExceeded"}]}}))
    with pytest.raises(client.YouTubeAPIError) as exc:
        client.get_channel()
    assert exc.value.status == 403 and exc.value.reason == "quotaExceeded"


# ── resumable upload ─────────────────────────────────────────────────────────

class UploadServer:
    """Session start + chunk endpoint that holds bytes, 503s once, and answers status probes."""

    def __init__(self, fail_on_chunk: int | None = None):
        self.data = b""
        self.fail_on_chunk = fail_on_chunk
        self.chunk_puts = 0
        self.ranges: list[str] = []
        self.metadata: dict = {}

    def start(self, request):
        self.metadata = json.loads(request.content)
        assert request.headers["X-Upload-Content-Length"]
        return httpx.Response(200, headers={"Location": "https://upload.example/session/abc"})

    def put(self, request):
        rng = request.headers["Content-Range"]
        self.ranges.append(rng)
        spec, total = rng.removeprefix("bytes ").split("/")
        total = int(total)
        if spec == "*":
            return self._state(total)
        self.chunk_puts += 1
        if self.fail_on_chunk == self.chunk_puts:
            return httpx.Response(503)
        start, end = (int(x) for x in spec.split("-"))
        assert start == len(self.data), "chunk must continue exactly where the server left off"
        self.data += request.content
        if len(self.data) == total:
            return httpx.Response(200, json={"id": "newvid", "snippet": {"title": "T"}})
        return self._state(total)

    def _state(self, total):
        if len(self.data) == total:
            return httpx.Response(200, json={"id": "newvid"})
        return httpx.Response(308, headers={"Range": f"bytes=0-{len(self.data) - 1}"} if self.data else {})


@pytest.fixture
def upload_server(connected):
    srv = UploadServer()
    connected.on("POST", "/upload/youtube/v3/videos", srv.start)
    connected.on("PUT", "/session/abc", srv.put)
    return srv


def test_resumable_upload_sends_chunks_in_order_and_resumes_after_a_server_error(tmp_path, upload_server):
    video = tmp_path / "clip.mp4"
    video.write_bytes(bytes(range(256)) * 4)  # 1024 bytes
    upload_server.fail_on_chunk = 2
    progress = []
    sleeps = []
    meta = upload.build_metadata("My video", "d", ["t"], privacy_status="private")
    result = upload.upload_file(video, meta, chunk_size=300, progress=lambda s, t: progress.append(s), sleep=sleeps.append)
    assert result["id"] == "newvid"
    assert upload_server.data == video.read_bytes()  # every byte exactly once, in order
    assert sleeps  # backed off after the 503
    assert any(r.startswith("bytes */") for r in upload_server.ranges)  # asked the server where to resume
    assert progress == sorted(progress) and progress[-1] == 1024
    assert upload_server.metadata["status"]["privacyStatus"] == "private"


def test_upload_gives_up_after_bounded_retries(tmp_path, upload_server, connected):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x" * 100)
    connected.on("PUT", "/session/abc", lambda r: httpx.Response(
        308 if r.headers["Content-Range"].startswith("bytes */") else 503))
    sleeps = []
    with pytest.raises(upload.UploadError):
        upload.upload_file(video, upload.build_metadata("t"), chunk_size=50, sleep=sleeps.append)
    assert len(sleeps) == upload.MAX_RETRIES


def test_upload_only_reads_video_files_and_defaults_to_private(tmp_path, upload_server):
    secret = tmp_path / "id_rsa"
    secret.write_text("PRIVATE KEY")
    with pytest.raises(service.ServiceError):
        service.start_upload(str(secret), "t", background=False)
    with pytest.raises(service.ServiceError):
        service.start_upload(str(tmp_path / "missing.mp4"), "t", background=False)

    video = tmp_path / "v.mp4"
    video.write_bytes(b"abc" * 10)
    job = service.start_upload(str(video), "Title", background=False)
    assert job["status"] == "done" and job["video_id"] == "newvid" and "session_uri" not in job
    assert upload_server.metadata["status"]["privacyStatus"] == "private"


def test_failed_upload_job_can_be_resumed_from_its_session(tmp_path, upload_server, monkeypatch):
    video = tmp_path / "v.mp4"
    video.write_bytes(b"z" * 600)
    monkeypatch.setattr(upload, "CHUNK_SIZE", 200)
    upload_server.fail_on_chunk = 2
    monkeypatch.setattr(upload, "MAX_RETRIES", 0)
    job = service.start_upload(str(video), "T", background=False)
    assert job["status"] == "failed" and job["error"]
    held = len(upload_server.data)
    assert 0 < held < 600
    upload_server.fail_on_chunk = None
    starts = len([c for c in upload_server.ranges])
    service.run_upload(job["id"])
    done = service.get_upload(job["id"])
    assert done["status"] == "done" and upload_server.data == video.read_bytes()
    assert len(upload_server.ranges) > starts


# ── comment replies need a human ─────────────────────────────────────────────

def _posting_server(g: FakeGoogle):
    posted = []

    def insert(request):
        posted.append(json.loads(request.content))
        return httpx.Response(200, json={"id": "reply-1"})

    g.on("POST", "/youtube/v3/comments", insert)
    return posted


def test_agent_drafting_never_posts_and_revising_replaces_the_open_draft(connected):
    posted = _posting_server(connected)
    out = json.loads(tools.handle_draft_reply({"comment_id": "c1", "text": "Thanks!", "author": "Ann", "original_text": "Great"}))
    assert out["draft"]["status"] == "pending"
    tools.handle_draft_reply({"comment_id": "c1", "text": "Thanks so much!"})
    pending = service.list_replies("pending")
    assert [r["draft"] for r in pending] == ["Thanks so much!"]
    assert posted == [] and not any("comments" in p for p in connected.paths())


def test_no_agent_tool_can_approve_or_post_a_reply(connected):
    posted = _posting_server(connected)
    draft = service.queue_reply("c1", "hi")
    for tool in (tools.handle_manage, tools.handle_read, tools.handle_calendar):
        for action in ("approve", "approve_reply", "post_reply", "reply"):
            res = json.loads(tool({"action": action, "reply_id": draft["id"], "comment_id": "c1", "text": "hi"}))
            assert "error" in res
    assert posted == [] and service.list_replies("pending")


def test_approval_posts_exactly_the_text_the_human_saw(connected):
    posted = _posting_server(connected)
    draft = service.queue_reply("c1", "Version A")
    service.queue_reply("c1", "Version B")  # the agent revises after the human opened the card
    with pytest.raises(service.ServiceError):
        service.approve_reply(draft["id"], "Version A")
    assert posted == []
    done = service.approve_reply(draft["id"], "Version B")
    assert done["status"] == "posted" and done["posted_id"] == "reply-1"
    assert posted == [{"snippet": {"parentId": "c1", "textOriginal": "Version B"}}]
    with pytest.raises(service.ServiceError):
        service.approve_reply(draft["id"], "Version B")  # cannot post twice
    assert len(posted) == 1


def test_rejected_and_failed_replies(connected):
    rejected = service.queue_reply("c2", "no")
    assert service.reject_reply(rejected["id"])["status"] == "rejected"
    with pytest.raises(service.ServiceError):
        service.approve_reply(rejected["id"], "no")

    connected.on("POST", "/youtube/v3/comments", httpx.Response(400, json={"error": {"code": 400, "message": "bad"}}))
    d = service.queue_reply("c3", "oops")
    with pytest.raises(client.YouTubeAPIError):
        service.approve_reply(d["id"], "oops")
    assert service.list_replies("failed")[0]["error"]
    assert service.edit_reply(d["id"], "fixed")["status"] == "pending"


# ── calendar ─────────────────────────────────────────────────────────────────

def test_calendar_roundtrip_through_the_tool(google):
    add = lambda **kw: json.loads(tools.handle_calendar({"action": "add", **kw}))
    b = add(date="2026-12-10", title="B", tags=["x"])
    add(date="2026-12-01", title="A", status="scripted")
    listed = json.loads(tools.handle_calendar({"action": "list"}))["entries"]
    assert [e["title"] for e in listed] == ["A", "B"] and listed[1]["tags"] == ["x"]
    only = json.loads(tools.handle_calendar({"action": "list", "start": "2026-12-05", "end": "2026-12-31"}))["entries"]
    assert [e["title"] for e in only] == ["B"]
    upd = json.loads(tools.handle_calendar({"action": "update", "entry_id": b["id"], "status": "scheduled", "video_id": "v9"}))
    assert upd["status"] == "scheduled" and upd["video_id"] == "v9" and upd["title"] == "B"
    assert "error" in add(date="12/01", title="bad date")
    assert "error" in json.loads(tools.handle_calendar({"action": "update", "entry_id": b["id"], "status": "nope"}))
    tools.handle_calendar({"action": "delete", "entry_id": b["id"]})
    assert len(json.loads(tools.handle_calendar({"action": "list"}))["entries"]) == 1


# ── REST API (what the desktop page calls) ───────────────────────────────────

@pytest.fixture
def api(connected):
    import importlib.util
    plugin_file = Path(__file__).resolve().parents[2] / "plugins" / "youtube" / "dashboard" / "plugin_api.py"
    spec = importlib.util.spec_from_file_location("youtube_plugin_api_under_test", plugin_file)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # pydantic resolves the models' annotations through it
    spec.loader.exec_module(mod)
    app = FastAPI()
    app.include_router(mod.router, prefix="/api/plugins/youtube")
    return TestClient(app)


def test_api_status_never_leaks_secrets_and_reports_channel(api, connected):
    connected.on("GET", "/youtube/v3/channels", {"items": [{"id": "UC1", "snippet": {"title": "Chan"}, "statistics": {"subscriberCount": "12"}}]})
    body = api.get("/api/plugins/youtube/status").json()
    assert body["connected"] and body["channel"]["title"] == "Chan" and body["channel"]["stats"]["subscribers"] == 12
    assert "client-secret" not in json.dumps(body) and "rt-1" not in json.dumps(body)


def test_api_approval_flow_and_stale_approval_conflict(api, connected):
    posted = _posting_server(connected)
    rid = api.post("/api/plugins/youtube/replies", json={"comment_id": "c1", "text": "A"}).json()["id"]
    bad = api.post(f"/api/plugins/youtube/replies/{rid}/approve", json={"text": "other"})
    assert bad.status_code == 400 and not posted
    ok = api.post(f"/api/plugins/youtube/replies/{rid}/approve", json={"text": "A"})
    assert ok.status_code == 200 and ok.json()["status"] == "posted" and len(posted) == 1
    assert api.get("/api/plugins/youtube/replies", params={"status": "posted"}).json()["replies"][0]["id"] == rid


def test_auth_failures_are_424_never_401_or_403(api, connected, monkeypatch):
    connected.refresh_token_value = "changed"
    r = api.get("/api/plugins/youtube/channel")
    assert r.status_code == 424 and r.json()["detail"]["code"] == "youtube_auth" and r.json()["detail"]["reauth"]

    monkeypatch.setenv(auth.ENV_REFRESH_TOKEN, "changed")
    connected.on("GET", "/youtube/v3/channels", httpx.Response(403, json={"error": {"code": 403, "message": "q",
                 "errors": [{"reason": "quotaExceeded"}]}}))
    r = api.get("/api/plugins/youtube/channel")
    assert r.status_code == 502 and r.json()["detail"]["reason"] == "quotaExceeded"


def test_api_setup_saves_client_and_thumbnail_upload(api, connected):
    assert api.post("/api/plugins/youtube/setup", json={"client_id": "n", "client_secret": "s"}).json()["configured"]
    sent = {}

    def thumb(request):
        sent.update(ct=request.headers["Content-Type"], n=len(request.content), vid=request.url.params["videoId"])
        return httpx.Response(200, json={"items": [{"default": {"url": "u"}}]})

    connected.on("POST", "/upload/youtube/v3/thumbnails/set", thumb)
    r = api.post("/api/plugins/youtube/videos/v1/thumbnail", files={"file": ("t.png", b"\x89PNG....", "image/png")})
    assert r.status_code == 200 and sent == {"ct": "image/png", "n": 8, "vid": "v1"}


def test_api_calendar_crud(api):
    created = api.post("/api/plugins/youtube/calendar", json={"date": "2026-12-20", "title": "Idea"}).json()
    api.patch(f"/api/plugins/youtube/calendar/{created['id']}", json={"status": "published"})
    got = api.get("/api/plugins/youtube/calendar").json()["entries"]
    assert got[0]["status"] == "published" and got[0]["title"] == "Idea"
    assert api.delete(f"/api/plugins/youtube/calendar/{created['id']}").status_code == 200
    assert api.delete(f"/api/plugins/youtube/calendar/{created['id']}").status_code == 400


# ── discovery ────────────────────────────────────────────────────────────────

def test_plugin_loads_through_real_discovery_when_enabled(google):
    import hermes_yaml as yaml
    from hermes_constants import get_hermes_home
    from hermes_cli import plugins as pmod
    from tools.registry import registry

    (get_hermes_home() / "config.yaml").write_text(yaml.safe_dump({"plugins": {"enabled": ["youtube"]}}))
    mgr = pmod.PluginManager()
    mgr.discover_and_load()
    loaded = mgr._plugins["youtube"]
    assert loaded.enabled, loaded.error
    for name in ("youtube_read", "youtube_manage", "youtube_draft_reply", "youtube_calendar"):
        assert registry.get_entry(name) is not None
    assert any(s.endswith(":youtube-studio") for s in mgr._plugin_skills)
