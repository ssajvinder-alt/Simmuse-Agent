"""Voice Studio dashboard plugin: REST routes mounted at /api/plugins/voice_studio/.

Thin wrappers over ``plugins.voice_studio`` (definitions, turn pipeline, telephony seam). The
desktop page talks to this through the plugin REST door; nothing here is core surface.
"""

# No ``from __future__ import annotations``: pydantic resolves the request models by runtime type.

import asyncio
import base64
import binascii
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from plugins.voice_studio import definition as D
from plugins.voice_studio import pipeline, providers, store, telephony

router = APIRouter()

MAX_AUDIO_BYTES = 12 * 1024 * 1024
_telephony = telephony.ADAPTERS["mock"]()


def _bad(exc: Exception, code: int = 400) -> HTTPException:
    return HTTPException(status_code=code, detail=str(exc))


class TurnRequest(BaseModel):
    agent_id: Optional[str] = None
    definition: Optional[dict[str, Any]] = Field(None, description="Unsaved draft; wins over agent_id")
    consent: bool = False
    text: Optional[str] = None
    audio_b64: Optional[str] = None
    audio_mime: str = "audio/webm"
    history: list[dict[str, str]] = Field(default_factory=list)
    step_index: int = 0
    turns_in_step: int = 0


class CallBody(BaseModel):
    agent_id: str
    to: str
    notice_announced: bool = False


class UtteranceBody(BaseModel):
    text: str


def _resolve_definition(agent_id: Optional[str], draft: Optional[dict[str, Any]]) -> dict[str, Any]:
    try:
        if draft is not None:
            return D.normalize(draft, agent_id=draft.get("id") or "draft")
        found = store.get_agent(agent_id or "")
    except D.DefinitionError as exc:
        raise _bad(exc) from exc
    if found is None:
        raise HTTPException(status_code=404, detail="agent not found")
    return found


@router.get("/meta")
async def meta() -> dict[str, Any]:
    return {
        "providers": providers.list_providers(),
        "defaults": pipeline.configured_defaults(),
        "disclosure": {"ai_disclosure": D.DEFAULT_AI_DISCLOSURE, "recording_notice": D.DEFAULT_RECORDING_NOTICE},
        "schema_version": D.SCHEMA_VERSION,
        "telephony": sorted(telephony.ADAPTERS),
    }


@router.get("/agents")
async def list_agents() -> dict[str, Any]:
    return {"agents": store.list_agents()}


@router.get("/agents/{agent_id}")
async def get_agent(agent_id: str) -> dict[str, Any]:
    try:
        found = store.get_agent(agent_id)
    except D.DefinitionError as exc:
        raise _bad(exc) from exc
    if found is None:
        raise HTTPException(status_code=404, detail="agent not found")
    return found


@router.put("/agents/{agent_id}")
async def save_agent(agent_id: str, body: dict[str, Any]) -> dict[str, Any]:
    try:
        return store.save_agent({**body, "id": agent_id})
    except D.DefinitionError as exc:
        raise _bad(exc) from exc


@router.delete("/agents/{agent_id}")
async def delete_agent(agent_id: str) -> dict[str, bool]:
    try:
        return {"deleted": store.delete_agent(agent_id)}
    except D.DefinitionError as exc:
        raise _bad(exc) from exc


@router.post("/agents/import")
async def import_agent(body: dict[str, Any]) -> dict[str, Any]:
    """Validate an exported definition and save it, suffixing the id if it already exists."""
    try:
        clean = D.import_payload(body)
        base, n = clean["id"], 1
        while store.get_agent(clean["id"]) is not None:
            n += 1
            clean["id"] = f"{base[:60]}-{n}"
        return store.save_agent(clean)
    except D.DefinitionError as exc:
        raise _bad(exc) from exc


@router.get("/agents/{agent_id}/export")
async def export_agent(agent_id: str) -> dict[str, Any]:
    return await get_agent(agent_id)


def _decode_audio(req: TurnRequest) -> Optional[providers.AudioClip]:
    if not req.audio_b64:
        return None
    if len(req.audio_b64) > MAX_AUDIO_BYTES * 4 // 3 + 4:
        raise HTTPException(status_code=413, detail="audio too large")
    try:
        data = base64.b64decode(req.audio_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise _bad(ValueError("audio_b64 is not valid base64")) from exc
    return providers.AudioClip(data, req.audio_mime)


@router.post("/turn")
async def turn(req: TurnRequest) -> dict[str, Any]:
    definition = _resolve_definition(req.agent_id, req.definition)
    if not req.consent:
        raise HTTPException(status_code=403, detail="recording consent has not been given for this session")
    audio = _decode_audio(req)
    if audio is None and not (req.text or "").strip():
        raise _bad(ValueError("send audio_b64 or text"))
    try:
        result = await asyncio.to_thread(
            pipeline.run_turn, definition, audio=audio, text=req.text, history=req.history,
            step_index=req.step_index, turns_in_step=req.turns_in_step)
    except providers.ProviderError as exc:
        raise _bad(exc, 502) from exc
    result["opening"] = D.opening_lines(definition)
    return result


@router.post("/telephony/calls")
async def start_call(body: CallBody) -> dict[str, Any]:
    _resolve_definition(body.agent_id, None)
    try:
        return _telephony.start_call(telephony.CallRequest(**body.model_dump())).to_dict()
    except telephony.TelephonyError as exc:
        raise _bad(exc) from exc


@router.post("/telephony/calls/{call_id}/utterance")
async def call_utterance(call_id: str, body: UtteranceBody) -> dict[str, str]:
    try:
        return {"reply": _telephony.deliver_utterance(call_id, body.text)}
    except telephony.TelephonyError as exc:
        raise _bad(exc, 404) from exc


@router.delete("/telephony/calls/{call_id}")
async def end_call(call_id: str) -> dict[str, Any]:
    try:
        return _telephony.end_call(call_id).to_dict()
    except telephony.TelephonyError as exc:
        raise _bad(exc, 404) from exc
