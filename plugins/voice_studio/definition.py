"""Voice agent definition: schema, validation, defaults, prompt composition, JSON export/import."""

from __future__ import annotations

import re
import time
from typing import Any

SCHEMA_VERSION = 1
KIND = "saju-rai.voice-agent"

# Shown/spoken at the start of every session. Editable wording, never removable: a blank value
# falls back to the default so an agent can never ship without a disclosure.
DEFAULT_AI_DISCLOSURE = "You are speaking with an AI voice assistant, not a human."
DEFAULT_RECORDING_NOTICE = (
    "This conversation may be recorded and transcribed. By continuing you consent to this."
)

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
MAX_TEXT = 20_000
MAX_ITEMS = 100


class DefinitionError(ValueError):
    """The definition is malformed; the message is safe to show the user."""


def valid_id(agent_id: Any) -> bool:
    return isinstance(agent_id, str) and bool(_ID_RE.match(agent_id))


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:64].strip("-")
    return slug or "voice-agent"


def _text(value: Any, field: str, default: str = "") -> str:
    if value is None:
        return default
    if not isinstance(value, str):
        raise DefinitionError(f"{field} must be a string")
    if len(value) > MAX_TEXT:
        raise DefinitionError(f"{field} is longer than {MAX_TEXT} characters")
    return value.strip()


def _items(value: Any, field: str) -> list[Any]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise DefinitionError(f"{field} must be a list")
    if len(value) > MAX_ITEMS:
        raise DefinitionError(f"{field} has more than {MAX_ITEMS} entries")
    return value


def _knowledge(raw: Any) -> list[dict[str, str]]:
    out = []
    for i, item in enumerate(_items(raw, "knowledge")):
        if not isinstance(item, dict):
            raise DefinitionError(f"knowledge[{i}] must be an object")
        text = _text(item.get("text"), f"knowledge[{i}].text")
        if text:
            out.append({"title": _text(item.get("title"), f"knowledge[{i}].title"), "text": text})
    return out


def _flow(raw: Any) -> list[dict[str, Any]]:
    out, seen = [], set()
    for i, item in enumerate(_items(raw, "flow")):
        if not isinstance(item, dict):
            raise DefinitionError(f"flow[{i}] must be an object")
        step_id = _text(item.get("id"), f"flow[{i}].id") or f"step-{i + 1}"
        if step_id in seen:
            raise DefinitionError(f"flow step id {step_id!r} is duplicated")
        seen.add(step_id)
        max_turns = item.get("max_turns", 0)
        if not isinstance(max_turns, int) or isinstance(max_turns, bool) or not 0 <= max_turns <= 100:
            raise DefinitionError(f"flow[{i}].max_turns must be an integer between 0 and 100")
        out.append({
            "id": step_id,
            "name": _text(item.get("name"), f"flow[{i}].name") or step_id,
            "instruction": _text(item.get("instruction"), f"flow[{i}].instruction"),
            "max_turns": max_turns,  # 0 = advance manually
        })
    return out


def _provider_pick(raw: Any) -> dict[str, str]:
    if raw is not None and not isinstance(raw, dict):
        raise DefinitionError("providers must be an object")
    raw = raw or {}
    return {k: _text(raw.get(k), f"providers.{k}") for k in ("stt", "llm", "tts")}


def _speed(value: Any) -> float:
    if value is None or value == "":
        return 1.0
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0.25 <= value <= 4.0:
        raise DefinitionError("voice.speed must be a number between 0.25 and 4.0")
    return float(value)


def normalize(raw: Any, *, agent_id: str | None = None, now: float | None = None) -> dict[str, Any]:
    """Validate ``raw`` and return the canonical definition dict (unknown keys dropped)."""
    if not isinstance(raw, dict):
        raise DefinitionError("definition must be an object")
    name = _text(raw.get("name"), "name")
    if not name:
        raise DefinitionError("name is required")
    agent_id = agent_id or raw.get("id") or slugify(name)
    if not valid_id(agent_id):
        raise DefinitionError("id must be lowercase letters, digits, '-' or '_' (max 64)")
    voice = raw.get("voice") if isinstance(raw.get("voice"), dict) else {}
    disclosure = raw.get("disclosure") if isinstance(raw.get("disclosure"), dict) else {}
    tools = [_text(t, "allowed_tools[]") for t in _items(raw.get("allowed_tools"), "allowed_tools")]
    stamp = now if now is not None else time.time()
    created = raw.get("created_at")
    return {
        "kind": KIND,
        "schema_version": SCHEMA_VERSION,
        "id": agent_id,
        "name": name,
        "persona": _text(raw.get("persona"), "persona"),
        "system_prompt": _text(raw.get("system_prompt"), "system_prompt"),
        "language": _text(raw.get("language"), "language") or "en",
        "voice": {"id": _text(voice.get("id"), "voice.id"), "speed": _speed(voice.get("speed"))},
        "providers": _provider_pick(raw.get("providers")),
        "knowledge": _knowledge(raw.get("knowledge")),
        "allowed_tools": sorted({t for t in tools if t}),
        "flow": _flow(raw.get("flow")),
        "disclosure": {
            "ai_disclosure": _text(disclosure.get("ai_disclosure"), "disclosure.ai_disclosure")
            or DEFAULT_AI_DISCLOSURE,
            "recording_notice": _text(disclosure.get("recording_notice"), "disclosure.recording_notice")
            or DEFAULT_RECORDING_NOTICE,
        },
        "created_at": created if isinstance(created, (int, float)) else stamp,
        "updated_at": stamp,
    }


def blank(name: str = "New voice agent") -> dict[str, Any]:
    return normalize({"name": name, "persona": "A friendly, concise phone assistant."})


def import_payload(raw: Any, *, now: float | None = None) -> dict[str, Any]:
    """Validate an exported definition. A definition holds no secrets (keys live in ``.env``),
    so the stored dict is itself the export format."""
    if isinstance(raw, dict) and raw.get("kind") not in (None, KIND):
        raise DefinitionError(f"unsupported export kind {raw.get('kind')!r}")
    version = raw.get("schema_version", SCHEMA_VERSION) if isinstance(raw, dict) else SCHEMA_VERSION
    if not isinstance(version, int) or version > SCHEMA_VERSION:
        raise DefinitionError(f"unsupported schema_version {version!r}")
    return normalize(raw, now=now)


def compose_system_prompt(definition: dict[str, Any], step_index: int | None = None) -> str:
    """The text the LLM stage receives as its system message (disclosure rules always included)."""
    parts = []
    if definition["persona"]:
        parts.append(f"Persona: {definition['persona']}")
    if definition["system_prompt"]:
        parts.append(definition["system_prompt"])
    parts.append(
        f"Reply in language: {definition['language']}. You are speaking aloud: keep replies short, "
        "plain and free of markdown. If asked whether you are a human or a recording is made, answer "
        f"honestly. Disclosure: {definition['disclosure']['ai_disclosure']}"
    )
    if definition["knowledge"]:
        parts.append("Knowledge (use only when relevant):\n" + "\n".join(
            f"- {k['title'] + ': ' if k['title'] else ''}{k['text']}" for k in definition["knowledge"]))
    flow = definition["flow"]
    if flow and step_index is not None and 0 <= step_index < len(flow):
        step = flow[step_index]
        parts.append(f"Current call step {step_index + 1}/{len(flow)} ({step['name']}): {step['instruction']}")
    return "\n\n".join(parts)


def opening_lines(definition: dict[str, Any]) -> list[str]:
    """Consent + disclosure, in the order they are spoken/shown before the first user turn."""
    d = definition["disclosure"]
    return [d["recording_notice"], d["ai_disclosure"]]
