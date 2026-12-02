"""Graph client contract: rate limits are respected, tokens never leak into URLs, errors are typed."""

from __future__ import annotations

import re

import httpx
import pytest

from plugins.meta_studio import graph
from plugins.meta_studio.graph import AuthError, GraphClient, GraphError, RateLimited
from tests.plugins.conftest_meta_studio import meta  # noqa: F401  (fixture)
from tests.plugins.meta_studio_fakes import graph_error, usage_header


def _client(sleeps=None, **kw):
    return GraphClient("tok", sleep=(sleeps.append if sleeps is not None else lambda _s: None), **kw)


def test_throttle_error_sets_cooldown_and_next_call_never_hits_network(meta):
    meta.on("GET", r"me", graph_error(4, "App request limit reached"), status=400)
    with _client() as client:
        with pytest.raises(RateLimited):
            client.get("me")
        calls_after_first = len(meta.calls)
        with pytest.raises(RateLimited) as again:
            client.get("me")
    assert len(meta.calls) == calls_after_first
    assert again.value.retry_after > 0


def test_regain_time_from_usage_header_drives_the_cooldown(meta):
    meta.on("GET", r"me", graph_error(80004, "too many calls"), status=400, headers=usage_header(100, regain_minutes=20))
    with _client() as client:
        with pytest.raises(RateLimited) as exc:
            client.get("me")
    assert exc.value.retry_after == 20 * 60


def test_high_usage_on_success_backs_off_before_meta_blocks_us(meta):
    meta.on("GET", r"me", {"id": "1"}, headers=usage_header(90))
    with _client() as client:
        assert client.get("me") == {"id": "1"}
        n = len(meta.calls)
        with pytest.raises(RateLimited):
            client.get("me")
    assert len(meta.calls) == n


def test_low_usage_does_not_back_off(meta):
    meta.on("GET", r"me", {"id": "1"}, headers=usage_header(20))
    with _client() as client:
        client.get("me")
        client.get("me")
    assert len(meta.calls) == 2


def test_transient_error_retries_with_backoff_then_succeeds(meta):
    state = {"n": 0}

    def flaky(request, params):
        state["n"] += 1
        return httpx.Response(500, json=graph_error(2, "temporary", is_transient=True)) if state["n"] == 1 \
            else httpx.Response(200, json={"id": "ok"})

    meta.routes.append(("GET", re.compile("me"), flaky))
    sleeps: list[float] = []
    with _client(sleeps) as client:
        assert client.get("me") == {"id": "ok"}
    assert state["n"] == 2 and sleeps == [2.0]


def test_transient_failures_are_bounded(meta):
    meta.on("GET", r"me", graph_error(2, "temporary", is_transient=True), status=500)
    with _client(max_retries=2) as client:
        with pytest.raises(GraphError):
            client.get("me")
    assert len(meta.calls) == 3


def test_expired_token_is_an_auth_error_and_not_retried(meta):
    meta.on("GET", r"me", graph_error(190, "token expired"), status=401)
    with _client() as client:
        with pytest.raises(AuthError):
            client.get("me")
    assert len(meta.calls) == 1


def test_token_travels_in_header_never_in_url_or_error_text(meta):
    meta.on("GET", r"me", graph_error(100, "Invalid parameter"), status=400)
    with GraphClient("super-secret-token", app_secret="shh") as client:
        with pytest.raises(GraphError) as exc:
            client.get("me", fields="id")
    request = meta.requests[0]
    assert "super-secret-token" not in str(request.url)
    assert request.headers["authorization"] == "Bearer super-secret-token"
    assert "appsecret_proof" in request.url.params
    assert "super-secret-token" not in str(exc.value)


def test_cooldown_is_per_credential(meta):
    meta.on("GET", r"me", graph_error(32, "page limit"), status=400)
    with GraphClient("token-a") as a, GraphClient("token-b") as b:
        with pytest.raises(RateLimited):
            a.get("me")
        n = len(meta.calls)
        with pytest.raises(RateLimited):
            b.get("me")  # b was never throttled, so it must reach the network
    assert len(meta.calls) == n + 1
    assert graph.cooldown_remaining("token-a") > 0


def test_paged_follows_next_and_stops_at_limit(meta):
    meta.on("GET", r"things", lambda r, p: {"data": [{"i": 1}, {"i": 2}],
                                            "paging": {"next": "https://graph.facebook.com/v23.0/more"}})
    meta.on("GET", r"more", {"data": [{"i": 3}, {"i": 4}]})
    with _client() as client:
        assert [x["i"] for x in client.paged("things", limit=3)] == [1, 2, 3]
        assert [x["i"] for x in client.paged("things", limit=10)] == [1, 2, 3, 4]
