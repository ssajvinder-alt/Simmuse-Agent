"""One conversational turn: audio/text -> STT -> LLM -> TTS, timed per stage.

The server is stateless: the caller sends the running ``history`` and ``step_index`` and gets
back the new turn. Nothing is persisted here, so no audio or transcript is retained unless the
user exports it. A failing stage never loses earlier stages' output (a TTS failure still returns
the reply text), and STT/TTS fall back to the offline ``hermes-local`` adapter once.
"""

from __future__ import annotations

import time
from typing import Any

from plugins.voice_studio import providers as P
from plugins.voice_studio.definition import compose_system_prompt

MAX_HISTORY = 40
MAX_TEXT_CHARS = 4000
# stage -> provider names tried after the configured one (offline fallback)
_FALLBACKS = {"stt": (P.LOCAL_PROVIDER,), "llm": (), "tts": (P.LOCAL_PROVIDER,)}


def configured_defaults() -> dict[str, str]:
    """Default provider per stage from ``voice_studio.providers`` in config.yaml."""
    from hermes_cli.config import load_config_readonly

    section = (load_config_readonly().get("voice_studio") or {})
    picked = section.get("providers") if isinstance(section, dict) else None
    picked = picked if isinstance(picked, dict) else {}
    return {s: str(picked.get(s) or P.DEFAULT_PROVIDER) for s in P.STAGES}


def _ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


def _run_stage(stage: str, name: str, call, fallbacks: list[dict[str, str]]):
    """Run ``call(provider)``; on failure retry on each fallback. Returns ``(value, used_name)``."""
    attempts = [name, *(n for n in _FALLBACKS[stage] if n != name)]
    last_error = ""
    for i, candidate in enumerate(attempts):
        try:
            provider = P.get_provider(stage, candidate)
            if i and not provider.available():
                continue
            value = call(provider)
            return value, candidate
        except Exception as exc:  # health: allow BLE001 -- provider SDKs raise anything; surfaced in the turn
            last_error = P._error_text(exc)
            fallbacks.append({"stage": stage, "provider": candidate, "error": last_error})
    raise P.ProviderError(last_error or f"{stage} failed")


def _messages(definition: dict[str, Any], history: list[dict[str, str]], user_text: str,
              step_index: int | None) -> list[dict[str, str]]:
    clean = [{"role": h["role"], "content": h["content"]} for h in history
             if isinstance(h, dict) and h.get("role") in ("user", "assistant") and isinstance(h.get("content"), str)]
    return [{"role": "system", "content": compose_system_prompt(definition, step_index)},
            *clean[-MAX_HISTORY:], {"role": "user", "content": user_text}]


def next_step_index(definition: dict[str, Any], step_index: int, turns_in_step: int) -> int:
    flow = definition["flow"]
    if not flow:
        return 0
    limit = flow[min(step_index, len(flow) - 1)]["max_turns"]
    if limit and turns_in_step >= limit and step_index < len(flow) - 1:
        return step_index + 1
    return step_index


def run_turn(definition: dict[str, Any], *, audio: P.AudioClip | None = None, text: str | None = None,
             history: list[dict[str, str]] | None = None, step_index: int = 0,
             turns_in_step: int = 0) -> dict[str, Any]:
    """Execute one turn. Raises ``ProviderError`` only when STT/LLM fail (nothing to return)."""
    defaults = configured_defaults()
    pick = {s: definition["providers"].get(s) or defaults[s] for s in P.STAGES}
    latency = {"stt": 0, "llm": 0, "tts": 0, "total": 0}
    used = dict(pick)
    fallbacks: list[dict[str, str]] = []
    errors: list[str] = []
    started = time.perf_counter()

    if audio is not None:
        t = time.perf_counter()
        user_text, used["stt"] = _run_stage(
            "stt", pick["stt"], lambda p: p.transcribe(audio, language=definition["language"]), fallbacks)
        latency["stt"] = _ms(t)
    else:
        user_text = (text or "").strip()
    user_text = user_text[:MAX_TEXT_CHARS]
    if not user_text:
        raise P.ProviderError("no speech was recognised")

    flow = definition["flow"]
    step = min(max(step_index, 0), len(flow) - 1) if flow else None
    t = time.perf_counter()
    reply, used["llm"] = _run_stage(
        "llm", pick["llm"], lambda p: p.complete(_messages(definition, history or [], user_text, step)), fallbacks)
    latency["llm"] = _ms(t)
    reply = reply[:MAX_TEXT_CHARS]

    reply_audio = None
    if reply:
        t = time.perf_counter()
        try:
            reply_audio, used["tts"] = _run_stage(
                "tts", pick["tts"],
                lambda p: p.synthesize(reply, voice=definition["voice"]["id"], language=definition["language"],
                                       speed=definition["voice"]["speed"]), fallbacks)
        except P.ProviderError as exc:
            errors.append(f"tts: {exc}")
        latency["tts"] = _ms(t)
    latency["total"] = _ms(started)

    return {
        "user_text": user_text,
        "assistant_text": reply,
        "audio_b64": reply_audio.to_b64() if reply_audio else None,
        "audio_mime": reply_audio.mime if reply_audio else None,
        "latency_ms": latency,
        "providers": used,
        "fallbacks": fallbacks,
        "errors": errors,
        "step_index": step,
        # Where the call stands after this turn (auto-advances when the step's max_turns is reached).
        "next_step_index": next_step_index(definition, step, turns_in_step + 1) if step is not None else None,
    }
