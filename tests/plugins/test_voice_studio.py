"""Voice Studio plugin: definitions, provider pipeline (mock providers), REST door, telephony mock."""

import base64
import importlib.util
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from plugins.voice_studio import definition as D
from plugins.voice_studio import pipeline, providers, store, telephony

API_FILE = Path(__file__).resolve().parents[2] / "plugins" / "voice_studio" / "dashboard" / "plugin_api.py"


@pytest.fixture
def client():
    spec = importlib.util.spec_from_file_location("voice_studio_plugin_api", API_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    app = FastAPI()
    app.include_router(module.router, prefix="/api/plugins/voice_studio")
    return TestClient(app)


@pytest.fixture
def mock_defaults(monkeypatch):
    monkeypatch.setattr(pipeline, "configured_defaults", lambda: {"stt": "mock", "llm": "mock", "tts": "mock"})


URL = "/api/plugins/voice_studio"


def test_definition_always_carries_disclosure_and_consent_notice():
    d = D.normalize({"name": "Ada", "disclosure": {"ai_disclosure": "  ", "recording_notice": ""}})
    assert d["disclosure"]["ai_disclosure"] == D.DEFAULT_AI_DISCLOSURE
    assert d["disclosure"]["recording_notice"] == D.DEFAULT_RECORDING_NOTICE
    assert D.DEFAULT_AI_DISCLOSURE in D.compose_system_prompt(d)


def test_definition_rejects_bad_input():
    for bad in ({"name": ""}, {"name": "x", "id": "Bad Id"}, {"name": "x", "voice": {"speed": 99}},
                {"name": "x", "flow": [{"id": "a"}, {"id": "a"}]}, {"name": "x", "knowledge": "nope"}):
        with pytest.raises(D.DefinitionError):
            D.normalize(bad)


def test_prompt_includes_knowledge_and_current_flow_step():
    d = D.normalize({"name": "Ada", "knowledge": [{"title": "Hours", "text": "Open 9-5"}],
                     "flow": [{"id": "a", "name": "Greet", "instruction": "Say hi"},
                              {"id": "b", "name": "Close", "instruction": "Say bye"}]})
    prompt = D.compose_system_prompt(d, 1)
    assert "Hours: Open 9-5" in prompt and "step 2/2" in prompt and "Say bye" in prompt


def test_store_roundtrip_keeps_created_at(tmp_path):
    first = store.save_agent({"name": "Ada"})
    again = store.save_agent({**first, "persona": "changed", "created_at": 1})
    assert again["created_at"] == first["created_at"] and again["persona"] == "changed"
    assert [a["id"] for a in store.list_agents()] == ["ada"]
    assert store.delete_agent("ada") and store.get_agent("ada") is None


def test_store_refuses_path_traversal():
    with pytest.raises(D.DefinitionError):
        store.get_agent("../../etc/passwd")


def test_turn_reports_per_stage_latency_and_transcript(mock_defaults):
    d = D.normalize({"name": "Ada"})
    out = pipeline.run_turn(d, audio=providers.AudioClip(b"x", "audio/webm"))
    assert out["user_text"] and out["assistant_text"].startswith("You said:")
    assert set(out["latency_ms"]) == {"stt", "llm", "tts", "total"}
    assert out["audio_b64"] and out["errors"] == []


def test_stt_falls_back_to_local_adapter_once(monkeypatch, mock_defaults):
    class Broken(providers.SpeechToText):
        name = "broken"

        def transcribe(self, audio, *, language):
            raise RuntimeError("cloud down")

    providers.register_provider("stt", "broken", Broken)
    providers.register_provider("stt", providers.LOCAL_PROVIDER, lambda: providers.MockSTT("offline text"))
    d = D.normalize({"name": "Ada", "providers": {"stt": "broken"}})
    out = pipeline.run_turn(d, audio=providers.AudioClip(b"x", "audio/wav"))
    assert out["user_text"] == "offline text"
    assert out["providers"]["stt"] == providers.LOCAL_PROVIDER
    assert out["fallbacks"][0]["provider"] == "broken"
    providers.register_provider("stt", providers.LOCAL_PROVIDER, providers.HermesLocalSTT)


def test_tts_failure_keeps_reply_text(mock_defaults):
    class NoVoice(providers.SpeechSynth):
        name = "novoice"

        def synthesize(self, text, *, voice, language, speed):
            raise RuntimeError("no voice")

    providers.register_provider("tts", "novoice", NoVoice)
    d = D.normalize({"name": "Ada", "providers": {"tts": "novoice"}})
    out = pipeline.run_turn(d, text="hi")
    assert out["assistant_text"] and out["audio_b64"] is None and out["errors"]


def test_flow_auto_advances_after_max_turns():
    d = D.normalize({"name": "Ada", "flow": [{"id": "a", "max_turns": 2}, {"id": "b"}]})
    assert pipeline.next_step_index(d, 0, 1) == 0
    assert pipeline.next_step_index(d, 0, 2) == 1
    assert pipeline.next_step_index(d, 1, 50) == 1


def test_turn_reports_next_flow_step(mock_defaults):
    d = D.normalize({"name": "Ada", "flow": [{"id": "a", "max_turns": 2}, {"id": "b"}]})
    assert pipeline.run_turn(d, text="hi", step_index=0, turns_in_step=0)["next_step_index"] == 0
    assert pipeline.run_turn(d, text="hi", step_index=0, turns_in_step=1)["next_step_index"] == 1


def test_rest_crud_import_export_roundtrip(client):
    saved = client.put(f"{URL}/agents/ada", json={"name": "Ada", "persona": "p"}).json()
    exported = client.get(f"{URL}/agents/ada/export").json()
    assert exported == saved and exported["kind"] == D.KIND
    imported = client.post(f"{URL}/agents/import", json=exported).json()
    assert imported["id"] == "ada-2"
    assert client.post(f"{URL}/agents/import", json={**exported, "kind": "other"}).status_code == 400
    assert client.delete(f"{URL}/agents/ada").json() == {"deleted": True}
    assert client.get(f"{URL}/agents/ada").status_code == 404


def test_turn_requires_consent(client, mock_defaults):
    body = {"definition": {"name": "Ada"}, "text": "hello"}
    assert client.post(f"{URL}/turn", json=body).status_code == 403
    ok = client.post(f"{URL}/turn", json={**body, "consent": True})
    assert ok.status_code == 200
    data = ok.json()
    assert data["opening"] == D.opening_lines(D.normalize({"name": "Ada"}))
    assert data["latency_ms"]["total"] >= 0


def test_turn_accepts_audio_and_rejects_garbage(client, mock_defaults):
    audio = base64.b64encode(b"fake").decode()
    ok = client.post(f"{URL}/turn", json={"definition": {"name": "Ada"}, "consent": True, "audio_b64": audio})
    assert ok.status_code == 200 and ok.json()["user_text"]
    bad = client.post(f"{URL}/turn", json={"definition": {"name": "Ada"}, "consent": True, "audio_b64": "!!"})
    assert bad.status_code == 400


def test_meta_lists_providers_and_defaults(client):
    meta = client.get(f"{URL}/meta").json()
    names = {s: {p["name"] for p in rows} for s, rows in meta["providers"].items()}
    assert {"hermes", "hermes-local", "mock"} <= names["stt"] and "mock" in names["llm"]
    assert meta["disclosure"]["ai_disclosure"] == D.DEFAULT_AI_DISCLOSURE


def test_telephony_mock_requires_announced_notice(client):
    client.put(f"{URL}/agents/ada", json={"name": "Ada"})
    refused = client.post(f"{URL}/telephony/calls", json={"agent_id": "ada", "to": "+15550100"})
    assert refused.status_code == 400
    call = client.post(f"{URL}/telephony/calls",
                       json={"agent_id": "ada", "to": "+15550100", "notice_announced": True}).json()
    reply = client.post(f"{URL}/telephony/calls/{call['call_id']}/utterance", json={"text": "hi"}).json()
    assert "hi" in reply["reply"]
    ended = client.delete(f"{URL}/telephony/calls/{call['call_id']}").json()
    assert ended["status"] == "ended" and len(ended["transcript"]) == 2
    assert client.post(f"{URL}/telephony/calls/{call['call_id']}/utterance", json={"text": "x"}).status_code == 404


def test_telephony_adapter_contract_ended_call_rejects_audio():
    adapter = telephony.MockTelephonyAdapter()
    call = adapter.start_call(telephony.CallRequest("a", "+1", notice_announced=True))
    adapter.end_call(call.call_id)
    with pytest.raises(telephony.TelephonyError):
        adapter.deliver_utterance(call.call_id, "late")

