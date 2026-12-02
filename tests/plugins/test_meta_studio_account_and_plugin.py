"""OAuth, secret handling, insights, tools and real plugin discovery for meta_studio."""

from __future__ import annotations

import json
import re
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from plugins.meta_studio import accounts, config, insights, media, publisher, store, tools
from plugins.meta_studio.graph import GraphError
from tests.plugins.conftest_meta_studio import meta  # noqa: F401  (fixture)

REDIRECT = "https://example.com/meta/callback"


@pytest.fixture
def cfg_redirect(meta):
    from hermes_constants import get_hermes_home
    (get_hermes_home() / "config.yaml").write_text(f"meta_studio:\n  oauth_redirect_uri: {REDIRECT}\n")
    return meta


def test_login_url_carries_scopes_redirect_and_a_state(cfg_redirect):
    login = accounts.login_url()
    query = parse_qs(urlparse(login["url"]).query)
    assert query["client_id"] == ["app-1"] and query["redirect_uri"] == [REDIRECT]
    assert query["state"] == [login["state"]]
    assert "instagram_content_publish" in query["scope"][0] and "pages_messaging" in query["scope"][0]
    assert "client_secret" not in login["url"] and "secret-1" not in login["url"]


def test_login_requires_configuration(meta):
    with pytest.raises(ValueError, match="oauth_redirect_uri"):
        accounts.login_url()


def test_complete_login_stores_only_the_long_lived_token_in_dotenv(cfg_redirect):
    from hermes_constants import get_hermes_home
    meta = cfg_redirect
    meta.on("POST", r"oauth/access_token", lambda r, p: {"access_token": "long-lived-xyz"}
            if p.get("grant_type") == "fb_exchange_token" else {"access_token": "short-abc"})
    login = accounts.login_url()
    code, state = accounts.parse_redirect(f"{REDIRECT}?code=CODE1&state={login['state']}")
    result = accounts.complete_login(code, state)
    assert [a["ig_username"] for a in result] == ["acme"]
    exchange = [p for _, path, p in meta.calls if path == "oauth/access_token"]
    assert exchange[0]["code"] == "CODE1" and exchange[1]["fb_exchange_token"] == "short-abc"
    assert "long-lived-xyz" in (get_hermes_home() / ".env").read_text()
    db = (get_hermes_home() / "meta_studio" / "studio.db").read_bytes()
    assert b"long-lived-xyz" not in db and b"page-token-1" not in db and b"secret-1" not in db
    # client_secret travels in the POST body, not the URL
    assert all("secret-1" not in str(r.url) for r in meta.requests)


def test_state_is_single_use_and_wrong_state_never_reaches_meta(cfg_redirect):
    meta = cfg_redirect
    login = accounts.login_url()
    with pytest.raises(PermissionError):
        accounts.complete_login("CODE", "forged")
    assert "oauth/access_token" not in meta.paths()
    meta.on("POST", r"oauth/access_token", {"access_token": "t"})
    accounts.complete_login("CODE", login["state"])
    with pytest.raises(PermissionError):
        accounts.complete_login("CODE", login["state"])


def test_expired_state_is_rejected(cfg_redirect):
    login = accounts.login_url()
    store.execute("UPDATE oauth_states SET expires_at = ?", [time.time() - 1])
    with pytest.raises(PermissionError):
        accounts.complete_login("CODE", login["state"])


def test_parse_redirect_surfaces_meta_errors():
    with pytest.raises(ValueError, match="denied"):
        accounts.parse_redirect(f"{REDIRECT}?error=access_denied&error_description=denied&state=s")
    with pytest.raises(ValueError, match="code"):
        accounts.parse_redirect(REDIRECT)


def test_disconnect_removes_the_token_and_accounts(meta):
    from hermes_constants import get_hermes_home
    (get_hermes_home() / ".env").write_text("META_USER_ACCESS_TOKEN=user-token-1\n")
    accounts.disconnect()
    assert "META_USER_ACCESS_TOKEN" not in (get_hermes_home() / ".env").read_text()
    assert accounts.list_accounts() == []


def test_account_removed_on_meta_side_is_dropped_on_refresh(meta):
    assert len(accounts.list_accounts()) == 1
    meta.routes[:] = [r for r in meta.routes if r[1].pattern != "me/accounts"]
    meta.on("GET", r"me/accounts", {"data": []})
    assert accounts.sync_accounts() == []


def test_ambiguous_account_is_an_error_not_a_guess(meta):
    store.execute("INSERT INTO accounts (page_id, page_name) VALUES ('P2', 'Other')")
    with pytest.raises(ValueError, match="page_id"):
        accounts.resolve_account()


def test_insights_report_unavailable_metrics_individually(meta):
    def answer(request, params):
        if params["metric"] == "views":
            return httpx.Response(400, json={"error": {"message": "metric no longer supported", "code": 100}})
        return httpx.Response(200, json={"data": [{"name": params["metric"], "total_value": {"value": 42}}]})

    meta.routes.append(("GET", re.compile(r"IG1/insights"), answer))
    result = insights.account_insights(platform="instagram", days=7)
    assert result["metrics"]["reach"] == 42 and "views" in result["unavailable"]


def test_post_insights_require_a_published_post(meta):
    post = publisher.create_post(platform="facebook", kind="post", caption="x")
    with pytest.raises(ValueError, match="not published"):
        insights.post_insights(post["id"])


def test_media_library_rules(meta, tmp_path):
    with pytest.raises(ValueError, match="https"):
        media.add_media(url="http://insecure.example.com/a.jpg")
    with pytest.raises(ValueError, match="Unsupported"):
        media.add_media(url="https://example.com/doc.pdf")
    item = media.add_media(url="https://example.com/a.jpg", tags=["promo"])
    assert [m["id"] for m in media.list_media(tag="promo")] == [item["id"]]
    post = publisher.create_post(platform="instagram", kind="post", media_ids=[item["id"]])
    with pytest.raises(ValueError, match="unpublished posts"):
        media.delete_media(item["id"])
    publisher.cancel_post(post["id"], "human")
    media.delete_media(item["id"])


def test_tools_wrap_expected_failures_as_json(meta):
    out = json.loads(tools.HANDLERS["meta_studio_posts"]({"action": "create", "platform": "instagram"}))
    assert out["success"] is False and "media item" in out["error"]
    out = json.loads(tools.HANDLERS["meta_studio_posts"]({"action": "bogus"}))
    assert out["success"] is False


def test_agent_created_post_reports_that_it_awaits_approval(meta):
    item = media.add_media(url="https://example.com/a.jpg")
    out = json.loads(tools.HANDLERS["meta_studio_posts"]({
        "action": "create", "platform": "instagram", "kind": "post", "media_ids": [item["id"]],
        "caption": "hi", "scheduled_at": "2030-01-01T10:00:00+00:00"}))
    assert out["post"]["status"] == "pending_approval" and "approve" in out["note"]
    status = json.loads(tools.HANDLERS["meta_studio_status"]({}))
    assert status["awaiting_human_approval"]["posts"] == 1


def test_tools_are_unavailable_until_connected(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    for name in ("META_APP_ID", "META_APP_SECRET", "META_USER_ACCESS_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    assert tools.check_requirements() is False
    monkeypatch.setenv("META_APP_ID", "a")
    monkeypatch.setenv("META_APP_SECRET", "b")
    monkeypatch.setenv("META_USER_ACCESS_TOKEN", "c")
    assert tools.check_requirements() is True


def test_plugin_loads_through_real_discovery_when_enabled(tmp_path, monkeypatch):
    import hermes_yaml as yaml
    from hermes_cli import plugins as pmod
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    (tmp_path / "config.yaml").write_text(yaml.safe_dump({"plugins": {"enabled": ["meta_studio"]}}))
    mgr = pmod.PluginManager()
    mgr.discover_and_load()
    loaded = mgr._plugins["meta_studio"]
    assert loaded.enabled and not loaded.error
    from tools.registry import registry
    assert {"meta_studio_posts", "meta_studio_inbox"} <= set(registry.get_all_tool_names())
    assert any(name.endswith(":studio") for name in mgr._plugin_skills)


def test_plugin_is_opt_in(tmp_path, monkeypatch):
    from hermes_cli import plugins as pmod
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    mgr = pmod.PluginManager()
    mgr.discover_and_load()
    assert not mgr._plugins["meta_studio"].enabled


def test_unexpected_meta_failure_does_not_leak_a_token(meta):
    meta.on("POST", r"P1/feed", {"error": {"message": "bad", "code": 100}}, status=400)
    post = publisher.create_post(platform="facebook", kind="post", caption="x", scheduled_at=time.time() - 1)
    with pytest.raises(GraphError):
        publisher.publish_post(post["id"])
    error = publisher.get_post(post["id"])["error"]
    assert "page-token-1" not in error and config.user_token() not in error
