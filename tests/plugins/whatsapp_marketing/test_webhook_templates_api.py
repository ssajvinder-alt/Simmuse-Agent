"""Webhook ingestion, template management, the dashboard API and the agent tool."""

import json

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from plugins.whatsapp_marketing import analytics, campaigns, contacts, inbox, store, templates, tools, webhook
from plugins.whatsapp_marketing.dashboard import plugin_api

from .conftest import approved_template, make_contact


def _messages_change(messages=None, statuses=None, phone_number_id="PNID"):
    return {"field": "messages", "value": {
        "metadata": {"phone_number_id": phone_number_id},
        "contacts": [{"wa_id": "919876543210", "profile": {"name": "Asha K"}}],
        "messages": messages or [], "statuses": statuses or []}}


def _text(body, wamid="wamid.in", frm="919876543210", ts=None):
    return {"id": wamid, "from": frm, "type": "text", "timestamp": str(int(ts or store.now())), "text": {"body": body}}


def _sent_campaign(mock_graph):
    approved_template()
    c = make_contact()
    camp = campaigns.create("Sale", "diwali_offer", "en", params=["{name}"])
    campaigns.schedule(camp["id"])
    campaigns.tick(client=mock_graph.client())
    return c, camp["id"], "wamid.1"


# --- delivery receipts / replies ----------------------------------------------------

def test_status_receipts_feed_analytics_and_never_regress(mock_graph):
    _, cid, wamid = _sent_campaign(mock_graph)
    ts = int(store.now())
    for state in ("delivered", "read", "delivered"):  # late duplicate must not downgrade
        webhook.handle_change(_messages_change(statuses=[{"id": wamid, "status": state, "timestamp": str(ts)}]))
    stats = analytics.campaign_stats(cid)
    assert (stats["sent"], stats["delivered"], stats["read"]) == (1, 1, 1)
    assert stats["delivery_rate"] == 1.0 and stats["read_rate"] == 1.0
    with store.connect() as conn:
        assert conn.execute("SELECT status FROM campaign_messages").fetchone()[0] == "read"


def test_reply_is_attributed_to_the_campaign_and_lands_in_the_inbox(mock_graph):
    _, cid, _ = _sent_campaign(mock_graph)
    claimed = webhook.handle_change(_messages_change([_text("Is this still available?")]))
    assert claimed == set()  # the agent may still see an ordinary message
    assert analytics.campaign_stats(cid)["replied"] == 1
    [thread] = inbox.threads()
    assert thread["unread"] == 1 and thread["window_open"] and thread["last_body"] == "Is this still available?"
    assert inbox.thread("919876543210")[0]["campaign_id"] == cid
    inbox.mark_read("919876543210")
    assert inbox.threads()[0]["unread"] == 0


def test_duplicate_webhook_delivery_is_idempotent(mock_graph):
    _sent_campaign(mock_graph)
    for _ in range(2):
        webhook.handle_change(_messages_change([_text("hello", wamid="wamid.dup")]))
    assert len(inbox.thread("919876543210")) == 1


# --- opt-out / opt-in ----------------------------------------------------------------

@pytest.mark.parametrize("text", ["STOP", "stop.", " Unsubscribe ", "Opt out", "STOP ALL!"])
def test_opt_out_keywords_opt_the_contact_out_and_are_consumed(mock_graph, text):
    c, _, _ = _sent_campaign(mock_graph)
    claimed = webhook.handle_change(_messages_change([_text(text, wamid="wamid.stop")]))
    assert claimed == {"wamid.stop"}
    assert contacts.get_contact(c["id"])["consent_status"] == "opted_out"
    assert contacts.consent_history(c["id"])[-1]["source"] == "inbound_keyword"


def test_one_tap_opt_out_button_and_confirmation_message(mock_graph, monkeypatch):
    c, _, _ = _sent_campaign(mock_graph)
    client = mock_graph.client()
    monkeypatch.setattr(inbox.graph, "GraphClient", lambda *a, **k: client)
    button = {"id": "wamid.btn", "from": c["phone"], "type": "button", "timestamp": str(int(store.now())),
              "button": {"text": "Stop promotions", "payload": "STOP_PROMOTIONS"}}
    assert webhook.handle_change(_messages_change([button])) == {"wamid.btn"}
    assert contacts.get_contact(c["id"])["consent_status"] == "opted_out"
    confirmation = mock_graph.sends()[-1]
    assert confirmation["type"] == "text" and "unsubscribed" in confirmation["text"]["body"]


def test_stop_from_a_stranger_is_recorded_but_left_for_the_agent():
    claimed = webhook.handle_change(_messages_change([_text("stop", frm="919000000009", wamid="wamid.x")]))
    assert claimed == set()
    assert contacts.get_contact_by_phone("919000000009")["consent_status"] == "opted_out"


def test_start_resubscribes_only_a_contact_who_opted_out():
    c = make_contact()
    contacts.record_opt_out(c["phone"], "inbound_keyword")
    assert webhook.handle_change(_messages_change([_text("START", wamid="wamid.s1")])) == {"wamid.s1"}
    assert contacts.get_contact(c["id"])["consent_status"] == "opted_in"
    stranger = webhook.handle_change(_messages_change([_text("start", frm="919000000008", wamid="wamid.s2")]))
    assert stranger == set() and contacts.get_contact_by_phone("919000000008")["consent_status"] == "none"


def test_meta_user_stopped_marketing_error_opts_the_contact_out(mock_graph):
    c, _, wamid = _sent_campaign(mock_graph)
    webhook.handle_change(_messages_change(statuses=[{
        "id": wamid, "status": "failed", "timestamp": str(int(store.now())),
        "errors": [{"code": 131050, "title": "User opted out of marketing messages"}]}]))
    assert contacts.get_contact(c["id"])["consent_status"] == "opted_out"
    assert analytics.campaign_stats(1)["errors"] == {"131050": 1}


def test_webhook_for_another_phone_number_is_ignored():
    webhook.handle_change(_messages_change([_text("hi")], phone_number_id="SOMEONE_ELSE"))
    assert inbox.threads() == []


def test_observer_never_raises(monkeypatch):
    monkeypatch.setattr(webhook, "handle_change", lambda *a: 1 / 0)
    assert webhook.observer({"field": "messages", "value": {}}) == set()


def test_adapter_hands_changes_to_observers_and_skips_claimed_messages():
    import asyncio
    from gateway.platforms import whatsapp_common
    from plugins.platforms.whatsapp_cloud.adapter import WhatsAppCloudAdapter

    seen, ingested = [], []
    unregister = whatsapp_common.register_webhook_observer(lambda change, entry: (seen.append(change["field"]), {"wamid.consumed"})[1])
    adapter = object.__new__(WhatsAppCloudAdapter)
    adapter._webhook_identity_matches = lambda *a: True
    adapter._phone_number_id = "PNID"

    async def fake_ingest(raw, *_):
        ingested.append(raw["id"])

    adapter._ingest_message = fake_ingest
    payload = {"object": "whatsapp_business_account", "entry": [{"id": "WABA", "changes": [
        {"field": "message_template_status_update", "value": {}},
        {"field": "messages", "value": {"metadata": {}, "messages": [{"id": "wamid.consumed"}, {"id": "wamid.keep"}]}}]}]}
    try:
        asyncio.run(adapter._dispatch_payload(payload))
    finally:
        unregister()
    assert seen == ["message_template_status_update", "messages"] and ingested == ["wamid.keep"]


# --- templates ----------------------------------------------------------------------

def test_marketing_template_gets_an_opt_out_button_and_validates():
    comps = templates.build_components("Hi {{1}}, 20% off today.", footer="Reply STOP to opt out",
                                       example_values=["Asha"])
    assert comps[-1] == {"type": "BUTTONS", "buttons": [{"type": "QUICK_REPLY", "text": "Stop promotions"}]}
    assert templates.validate("sale_1", "en", "MARKETING", comps) == []
    assert templates.build_components("Your code {{1}}", example_values=["1"], category="UTILITY")[-1]["type"] == "BODY"


@pytest.mark.parametrize("name,body,expect", [
    ("Bad Name", "Hello there", "name must be"),
    ("ok_name", "Hi {{2}} only", "without gaps"),
    ("ok_name", "{{1}} starts with variable", "start or end"),
    ("ok_name", "x" * 1100, "1024"),
])
def test_template_validation_rules(name, body, expect):
    comps = templates.build_components(body, example_values=["a"])
    assert any(expect in e for e in templates.validate(name, "en", "MARKETING", comps))


def test_marketing_template_without_opt_out_button_is_rejected():
    comps = [{"type": "BODY", "text": "Buy now"}]
    assert any("opt-out" in e for e in templates.validate("promo", "en", "MARKETING", comps))


def test_submit_posts_to_meta_and_sync_pulls_approval_status(mock_graph):
    comps = templates.build_components("Big sale today", category="MARKETING")
    templates.save_draft("promo_one", "en", "MARKETING", comps)
    out = templates.submit("promo_one", "en", mock_graph.client())
    assert out["status"] == "PENDING" and out["meta_id"] == "meta-1"
    post = json.loads(next(r for r in mock_graph.requests if r.method == "POST").content)
    assert post["name"] == "promo_one" and post["category"] == "MARKETING"
    assert "WABA/message_templates" in str([r.url for r in mock_graph.requests])

    pages = [
        {"data": [{"id": "1", "name": "promo_one", "language": "en", "category": "MARKETING", "status": "APPROVED",
                   "components": comps}], "paging": {"cursors": {"after": "c1"}, "next": "x"}},
        {"data": [{"id": "2", "name": "other", "language": "en", "category": "UTILITY", "status": "REJECTED",
                   "rejected_reason": "INVALID_FORMAT", "components": comps}]}]
    mock_graph.responder = lambda r: httpx.Response(200, json=pages.pop(0))
    assert templates.sync(mock_graph.client()) == {"synced": 2}
    assert templates.get("promo_one", "en")["status"] == "APPROVED"
    assert templates.get("other", "en")["reason"] == "INVALID_FORMAT"


def test_template_status_webhook_and_edit_lock():
    templates.save_draft("promo_two", "en", "MARKETING", templates.build_components("Sale today"))
    with store.connect() as conn:
        conn.execute("UPDATE templates SET status='PENDING'")
    webhook.handle_change({"field": "message_template_status_update", "value": {
        "event": "REJECTED", "message_template_name": "promo_two", "message_template_language": "en",
        "reason": "ABUSIVE_CONTENT"}}, {"id": "WABA"})
    t = templates.get("promo_two", "en")
    assert (t["status"], t["reason"]) == ("REJECTED", "ABUSIVE_CONTENT")
    templates.save_draft("promo_two", "en", "MARKETING", templates.build_components("Sale today v2"))  # rejected → editable
    webhook.handle_change({"field": "message_template_status_update", "value": {
        "event": "APPROVED", "message_template_name": "promo_two", "message_template_language": "en"}}, {"id": "OTHER_WABA"})
    assert templates.get("promo_two", "en")["status"] == "DRAFT"  # foreign WABA ignored


# --- dashboard API + tool -----------------------------------------------------------------

@pytest.fixture
def api():
    app = FastAPI()
    app.include_router(plugin_api.router)
    return TestClient(app)


def test_api_import_consent_and_audience_flow(api, mock_graph, monkeypatch):
    csv_text = "phone,name,opt_in\n919876543210,Asha,yes\n919876543211,Ravi,\n"
    bad = api.post("/contacts/import", json={"csv": csv_text})
    assert bad.json()["opted_in"] == 0
    ok = api.post("/contacts/import", json={"csv": csv_text, "consent_source": "web form", "attest_consent": True,
                                            "list_name": "March"})
    assert ok.json()["opted_in"] == 1
    assert api.get("/contacts", params={"consent": "opted_in"}).json()["total"] == 1
    assert api.post("/contacts/opt-in", json={"phone": "919876543211", "source": ""}).status_code == 422
    approved_template()
    preview = api.post("/campaigns/preview", json={"name": "x", "template_name": "diwali_offer", "language": "en",
                                                   "params": ["{name}"]}).json()
    assert preview["eligible"] == 1 and preview["excluded"]["no_consent"] == 1
    created = api.post("/campaigns", json={"name": "Sale", "template_name": "diwali_offer", "params": ["{name}"]}).json()
    assert api.post(f"/campaigns/{created['id']}/schedule", json={}).json()["status"] == "scheduled"
    client = mock_graph.client()
    monkeypatch.setattr(campaigns.graph, "GraphClient", lambda *a, **k: client)
    campaigns.tick()
    assert api.get(f"/campaigns/{created['id']}").json()["stats"]["sent"] == 1
    assert api.get("/overview").json()["messages"]["sent"] == 1


def test_api_blocks_a_reply_outside_the_window_with_409(api):
    c = make_contact(consent=True)
    r = api.post(f"/inbox/{c['phone']}/reply", json={"text": "hi"})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "no_session"


def test_api_errors_map_to_http_status(api):
    assert api.post("/campaigns", json={"name": "x", "template_name": "nope"}).status_code == 400
    assert api.post("/campaigns/999/pause").status_code == 400
    assert api.post("/campaigns/1/bogus").status_code == 404


def test_agent_tool_drafts_but_cannot_start_a_send(mock_graph):
    out = json.loads(tools.handle({"action": "template_draft", "name": "promo_x", "language": "en",
                                   "body": "Hi {{1}}, sale!", "example_values": ["Asha"]}))
    assert out["success"] and out["template"]["status"] == "DRAFT"
    assert json.loads(tools.handle({"action": "campaign_start"}))["success"] is False
    assert json.loads(tools.handle({"action": "template_draft", "name": "Bad Name", "body": "x"}))["success"] is False
    assert tools.check_requirements() is True


def test_plugin_is_opt_in_and_registers_through_real_discovery(wm_env):
    import hermes_yaml as yaml
    from gateway.platforms import whatsapp_common
    from hermes_cli import plugins as pmod

    mgr = pmod.PluginManager()
    mgr.discover_and_load()
    assert not mgr._plugins["whatsapp-marketing"].enabled  # bundled plugins load only on opt-in
    (wm_env / "config.yaml").write_text(yaml.safe_dump({"plugins": {"enabled": ["whatsapp-marketing"]}}))
    mgr = pmod.PluginManager()
    try:
        mgr.discover_and_load()
        loaded = mgr._plugins["whatsapp-marketing"]
        assert loaded.enabled, loaded.error
        assert "whatsapp_marketing" in mgr._plugin_tool_names
        assert webhook.observer in whatsapp_common._WEBHOOK_OBSERVERS
    finally:
        if webhook.observer in whatsapp_common._WEBHOOK_OBSERVERS:
            whatsapp_common._WEBHOOK_OBSERVERS.remove(webhook.observer)
