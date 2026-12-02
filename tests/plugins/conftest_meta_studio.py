"""Fixtures for the meta_studio tests (imported by name from each test module)."""

from __future__ import annotations

import pytest

from plugins.meta_studio import graph
from tests.plugins.meta_studio_fakes import FakeMeta

PAGE = {"id": "P1", "name": "Acme", "access_token": "page-token-1",
        "instagram_business_account": {"id": "IG1", "username": "acme"}}


@pytest.fixture
def meta(tmp_path, monkeypatch) -> FakeMeta:
    """Isolated HERMES_HOME, app credentials + user token in env, mocked Graph transport."""
    home = tmp_path / ".hermes"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.setenv("META_APP_ID", "app-1")
    monkeypatch.setenv("META_APP_SECRET", "secret-1")
    monkeypatch.setenv("META_USER_ACCESS_TOKEN", "user-token-1")
    fake = FakeMeta()
    fake.on("GET", r"me/accounts", {"data": [PAGE]})
    monkeypatch.setattr(graph, "default_transport", fake.transport)
    from plugins.meta_studio import publisher
    monkeypatch.setattr(publisher, "_sleep", lambda _s: None)
    graph.reset_cooldowns()
    from plugins.meta_studio import accounts
    accounts.sync_accounts()
    fake.calls.clear()
    fake.requests.clear()
    yield fake
    graph.reset_cooldowns()
