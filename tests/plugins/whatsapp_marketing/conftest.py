"""Shared fixtures: temp HERMES_HOME, Cloud API credentials, and a recording mock Graph API."""

from __future__ import annotations

import json

import httpx
import pytest

from plugins.whatsapp_marketing import campaigns, config, contacts, graph, store, templates


@pytest.fixture(autouse=True)
def wm_env(tmp_path, monkeypatch):
    home = tmp_path / ".hermes"
    home.mkdir()
    monkeypatch.setenv("HERMES_HOME", str(home))
    monkeypatch.setenv("WHATSAPP_CLOUD_PHONE_NUMBER_ID", "PNID")
    monkeypatch.setenv("WHATSAPP_CLOUD_ACCESS_TOKEN", "tok-secret")
    monkeypatch.setenv("WHATSAPP_CLOUD_WABA_ID", "WABA")
    monkeypatch.setitem(config.DEFAULTS, "quiet_hours", {"start": "", "end": "", "timezone": "UTC"})
    monkeypatch.setattr(campaigns, "_sleep", lambda s: None)
    monkeypatch.setattr(graph, "_sleep", lambda s: None)
    return home


class MockGraph:
    """Records every request and answers like the Graph API (override ``responder`` per test)."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.responder = self._default
        self._n = 0

    def _default(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/messages"):
            self._n += 1
            return httpx.Response(200, json={"messages": [{"id": f"wamid.{self._n}"}]})
        if request.method == "POST" and request.url.path.endswith("/message_templates"):
            return httpx.Response(200, json={"id": "meta-1", "status": "PENDING"})
        if request.method == "GET" and request.url.path.endswith("/message_templates"):
            return httpx.Response(200, json={"data": []})
        return httpx.Response(200, json={"success": True})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.responder(request)

    def sends(self) -> list[dict]:
        return [json.loads(r.content) for r in self.requests if r.url.path.endswith("/messages")]

    def client(self) -> graph.GraphClient:
        return graph.GraphClient(client=httpx.Client(transport=httpx.MockTransport(self)))


@pytest.fixture
def mock_graph() -> MockGraph:
    return MockGraph()


def make_contact(phone="919876543210", name="Asha", consent=True, source="website form", tags=None, attrs=None) -> dict:
    with store.connect() as conn:
        cid, _ = contacts.upsert_contact(conn, phone, name, tags or [], attrs or {})
        if consent:
            contacts._apply_opt_in(conn, cid, source, "evidence", store.now() - 86400 * 3, False)
    return contacts.get_contact(cid)  # type: ignore[return-value]


def approved_template(name="diwali_offer", language="en", category="MARKETING", body="Hi {{1}}, our sale is on!") -> dict:
    comps = templates.build_components(body, example_values=["Asha"], category=category)
    templates.save_draft(name, language, category, comps)
    with store.connect() as conn:
        conn.execute("UPDATE templates SET status='APPROVED' WHERE name=? AND language=?", (name, language))
    return templates.get(name, language)  # type: ignore[return-value]
