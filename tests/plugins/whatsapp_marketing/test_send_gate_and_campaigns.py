"""The send gate (consent, template approval, 24h window) and the paced campaign sender."""

import httpx
import pytest

from plugins.whatsapp_marketing import analytics, campaigns, compliance, config, contacts, graph, inbox, store

from .conftest import approved_template, make_contact


def _run_campaign(**kw):
    c = campaigns.create("Sale", "diwali_offer", "en", params=["{name|friend}"], **kw)
    campaigns.schedule(c["id"])
    return c["id"]


# --- the gate ----------------------------------------------------------------------

def test_template_gate_blocks_everyone_without_recorded_consent():
    tpl = approved_template()
    never_asked = make_contact(consent=False)
    with pytest.raises(compliance.SendBlocked) as e:
        compliance.authorize_template(never_asked, tpl)
    assert e.value.code == "no_consent"
    contacts.record_opt_in(never_asked["phone"], "form")
    contacts.record_opt_out(never_asked["phone"], "inbound_keyword")
    with pytest.raises(compliance.SendBlocked) as e:
        compliance.authorize_template(contacts.get_contact(never_asked["id"]), tpl)
    assert e.value.code == "opted_out"


def test_template_gate_requires_approved_template_and_respects_frequency_cap():
    c = make_contact()
    tpl = approved_template()
    pending = {**tpl, "status": "PENDING"}
    with pytest.raises(compliance.SendBlocked) as e:
        compliance.authorize_template(c, pending)
    assert e.value.code == "template_not_approved"
    recent = {**c, "last_marketing_at": store.now() - 3600}
    with pytest.raises(compliance.SendBlocked) as e:
        compliance.authorize_template(recent, tpl)
    assert e.value.code == "frequency_cap"


def test_session_window_is_24_hours_from_the_contacts_last_message():
    now = 1_000_000.0
    assert compliance.evaluate_session({"last_inbound_at": now - 23 * 3600}, now).allowed
    closed = compliance.evaluate_session({"last_inbound_at": now - 24 * 3600 - 1}, now)
    assert not closed.allowed and closed.code == "window_closed"
    assert compliance.evaluate_session({"last_inbound_at": None}, now).code == "no_session"


def test_graph_client_refuses_to_send_without_a_matching_authorization(mock_graph):
    client = mock_graph.client()
    with pytest.raises(PermissionError):
        client.send_template(None, "919876543210", "diwali_offer", "en")  # type: ignore[arg-type]
    with pytest.raises(PermissionError):
        compliance.SendAuthorization(object(), "919876543210", "template", "diwali_offer")  # cannot be forged
    c = make_contact()
    auth = compliance.authorize_template(c, approved_template())
    with pytest.raises(PermissionError):
        client.send_template(auth, "919999999999", "diwali_offer", "en")  # wrong recipient
    with pytest.raises(PermissionError):
        client.send_text(auth, c["phone"], "hi")  # wrong kind
    assert mock_graph.sends() == []


def test_reply_outside_the_window_is_refused_and_inside_is_sent(mock_graph):
    c = make_contact(consent=False)
    with pytest.raises(compliance.SendBlocked):
        inbox.reply(c["phone"], "hello", mock_graph.client())
    inbox.record_inbound(c["phone"], "wamid.in1", "text", "hi there", store.now() - 600)
    inbox.reply(c["phone"], "hello", mock_graph.client())
    assert mock_graph.sends()[0]["text"]["body"] == "hello"
    with store.connect() as conn:
        conn.execute("UPDATE contacts SET last_inbound_at=?", (store.now() - 25 * 3600,))
    with pytest.raises(compliance.SendBlocked):
        inbox.reply(c["phone"], "late", mock_graph.client())


# --- campaigns ---------------------------------------------------------------------

def test_campaign_sends_only_to_opted_in_contacts(mock_graph):
    approved_template()
    ok = make_contact("919876543210", "Asha")
    make_contact("919876543211", "NoConsent", consent=False)
    out = make_contact("919876543212", "OptedOut")
    contacts.record_opt_out(out["phone"], "inbound_keyword")
    cid = _run_campaign()
    report = campaigns.tick(client=mock_graph.client())
    sends = mock_graph.sends()
    assert [s["to"] for s in sends] == [ok["phone"]]
    assert sends[0]["template"]["components"][0]["parameters"][0]["text"] == "Asha"
    assert report["sent"] == 1 and campaigns.get(cid)["status"] == "completed"


def test_marketing_template_send_carries_the_one_tap_opt_out_payload(mock_graph):
    approved_template()
    make_contact()
    _run_campaign()
    campaigns.tick(client=mock_graph.client())
    button = next(c for c in mock_graph.sends()[0]["template"]["components"] if c["type"] == "button")
    assert button["parameters"][0]["payload"] == config.settings()["opt_out_button_payload"]


def test_consent_is_rechecked_at_send_time(mock_graph):
    approved_template()
    a, b = make_contact("919876543210", "A"), make_contact("919876543211", "B")
    _run_campaign()
    # B opts out after A's message goes out, before their own
    real_send = graph.GraphClient.send_template

    def opt_out_b_after_a(self, auth, to, *args, **kw):
        wamid = real_send(self, auth, to, *args, **kw)
        contacts.record_opt_out(b["phone"], "inbound_keyword")
        return wamid

    graph.GraphClient.send_template = opt_out_b_after_a  # type: ignore[method-assign]
    try:
        report = campaigns.tick(client=mock_graph.client())
    finally:
        graph.GraphClient.send_template = real_send  # type: ignore[method-assign]
    assert [s["to"] for s in mock_graph.sends()] == [a["phone"]]
    assert report["skipped"] == 1
    with store.connect() as conn:
        row = conn.execute("SELECT status, error_code FROM campaign_messages WHERE contact_id=?", (b["id"],)).fetchone()
    assert (row["status"], row["error_code"]) == ("skipped", "opted_out")


def test_schedule_requires_approved_template_and_an_opted_in_audience():
    make_contact(consent=False)
    approved_template()
    c = campaigns.create("Sale", "diwali_offer", "en", params=["{name}"])
    with pytest.raises(ValueError, match="no opted-in"):
        campaigns.schedule(c["id"])
    make_contact("919876543299")
    with store.connect() as conn:
        conn.execute("UPDATE templates SET status='PENDING'")
    with pytest.raises(ValueError, match="APPROVED"):
        campaigns.schedule(c["id"])


def test_future_schedule_does_not_send_early(mock_graph):
    approved_template()
    make_contact()
    c = campaigns.create("Sale", "diwali_offer", "en", params=["{name}"])
    campaigns.schedule(c["id"], at=store.now() + 3600)
    assert campaigns.tick(client=mock_graph.client())["sent"] == 0
    assert campaigns.tick(now=store.now() + 3601, client=mock_graph.client())["sent"] == 1


def test_segmentation_by_tags_attrs_and_list(mock_graph):
    approved_template()
    make_contact("919876543210", "A", tags=["vip"], attrs={"city": "Delhi"})
    make_contact("919876543211", "B", tags=["vip"], attrs={"city": "Pune"})
    make_contact("919876543212", "C", tags=["vip", "snooze"], attrs={"city": "Delhi"})
    segment = {"tags_all": ["vip"], "exclude_tags": ["snooze"], "attrs": {"city": "delhi"}}
    preview = campaigns.preview_spec("diwali_offer", "en", None, segment, ["{name}"])
    assert preview["eligible"] == 1 and preview["sample"][0]["name"] == "A"
    lst = contacts.create_list("Pune folks")
    contacts.add_to_list(lst["id"], [contacts.get_contact_by_phone("919876543211")["id"]])
    assert campaigns.preview_spec("diwali_offer", "en", lst["id"], {}, ["{name}"])["eligible"] == 1


def test_rate_limit_paces_sends_and_daily_cap_stops_them(mock_graph, monkeypatch):
    approved_template()
    for i in range(5):
        make_contact(f"9198765432{i:02d}", f"N{i}")
    monkeypatch.setattr(config, "settings", lambda: {**config.DEFAULTS, "rate_limit_per_second": 4, "daily_cap": 3,
                                                     "quiet_hours": {"start": "", "end": "", "timezone": "UTC"}})
    pauses: list[float] = []
    monkeypatch.setattr(campaigns, "_sleep", pauses.append)
    cid = _run_campaign()
    report = campaigns.tick(client=mock_graph.client())
    assert len(mock_graph.sends()) == 3 and report["stopped"] == "daily_cap"
    assert pauses == [0.25, 0.25, 0.25]
    assert campaigns.get(cid)["status"] == "running"  # resumes after the 24h window rolls


def test_quiet_hours_pause_sending(mock_graph, monkeypatch):
    approved_template()
    make_contact()
    _run_campaign()
    monkeypatch.setattr(config, "settings", lambda: {**config.DEFAULTS, "quiet_hours": {"start": "00:00", "end": "23:59", "timezone": "UTC"}})
    assert campaigns.tick(client=mock_graph.client())["stopped"] == "quiet_hours"
    assert mock_graph.sends() == []


def test_missing_template_parameter_skips_that_contact(mock_graph):
    approved_template()
    make_contact("919876543210", name="")
    c = campaigns.create("Sale", "diwali_offer", "en", params=["{name}"])  # no fallback
    campaigns.schedule(c["id"])
    assert campaigns.tick(client=mock_graph.client())["skipped"] == 1
    assert mock_graph.sends() == []


def test_transient_api_errors_retry_then_pause_without_losing_the_message(mock_graph):
    approved_template()
    make_contact()
    cid = _run_campaign()
    mock_graph.responder = lambda r: httpx.Response(429, json={"error": {"message": "slow down", "code": 80007}})
    report = campaigns.tick(client=mock_graph.client())
    assert report["stopped"] == "api_unavailable" and len(mock_graph.requests) == graph.MAX_ATTEMPTS
    mock_graph.responder = mock_graph._default
    assert campaigns.tick(client=mock_graph.client())["sent"] == 1
    assert campaigns.get(cid)["status"] == "completed"


def test_permanent_api_error_marks_that_message_failed(mock_graph):
    approved_template()
    make_contact()
    cid = _run_campaign()
    mock_graph.responder = lambda r: httpx.Response(400, json={"error": {"message": "bad number", "code": 131026}})
    assert campaigns.tick(client=mock_graph.client())["failed"] == 1
    assert analytics.campaign_stats(cid)["errors"] == {"131026": 1}


def test_tick_lease_prevents_overlapping_runners(mock_graph):
    approved_template()
    make_contact()
    _run_campaign()
    assert campaigns._acquire_lease(store.now(), 60)
    assert campaigns.tick(client=mock_graph.client())["stopped"] == "another_tick_running"
    assert mock_graph.sends() == []


def test_cancel_stops_queued_messages(mock_graph):
    approved_template()
    make_contact()
    cid = _run_campaign()
    campaigns._materialize(campaigns.get(cid), store.now())
    campaigns.cancel(cid)
    assert campaigns.tick(client=mock_graph.client())["sent"] == 0


def test_credentials_missing_is_a_clear_error(monkeypatch):
    monkeypatch.delenv("WHATSAPP_CLOUD_ACCESS_TOKEN")
    with pytest.raises(graph.NotConfigured):
        graph.GraphClient().list_templates()
