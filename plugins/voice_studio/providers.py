"""Provider abstraction for the three turn stages (speech-to-text, chat model, text-to-speech).

Adapters delegate to the repo's existing voice stack instead of re-implementing providers:

* STT  -> ``tools.transcription_tools`` (``stt.provider`` in config.yaml: local faster-whisper, groq,
  openai, mistral, elevenlabs, ...). ``hermes-local`` forces the already-installed local backend.
* LLM  -> ``agent.auxiliary_client.call_llm`` under task ``voice_studio`` (override with
  ``auxiliary.voice_studio.provider/model`` in config.yaml; ``auto`` follows the main model).
* TTS  -> ``tools.tts_tool`` (``tts.provider``: edge, openai, elevenlabs, ...). ``hermes-local``
  forces the offline Piper engine.

API keys are resolved by those modules from ``.env`` / the credential pool; nothing here reads or
stores a secret. Third parties add backends with :func:`register_provider`.
"""

from __future__ import annotations

import base64
import json
import os
import struct
import tempfile
import wave
import io
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

STAGES = ("stt", "llm", "tts")
DEFAULT_PROVIDER = "hermes"
LOCAL_PROVIDER = "hermes-local"  # offline variant tried when the primary stage fails
_MIME_SUFFIX = {
    "audio/webm": ".webm", "audio/ogg": ".ogg", "audio/wav": ".wav", "audio/x-wav": ".wav",
    "audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/mp4": ".m4a", "audio/x-m4a": ".m4a",
    "audio/flac": ".flac",
}
_SUFFIX_MIME = {".mp3": "audio/mpeg", ".wav": "audio/wav", ".ogg": "audio/ogg", ".opus": "audio/ogg",
                ".flac": "audio/flac", ".m4a": "audio/mp4", ".webm": "audio/webm"}


class ProviderError(RuntimeError):
    """A stage failed; the message is safe to show the user (never contains a secret)."""


@dataclass
class AudioClip:
    data: bytes
    mime: str

    def to_b64(self) -> str:
        return base64.b64encode(self.data).decode("ascii")


class SpeechToText(ABC):
    name: str

    def available(self) -> bool:
        return True

    @abstractmethod
    def transcribe(self, audio: AudioClip, *, language: str) -> str: ...


class ChatModel(ABC):
    name: str

    def available(self) -> bool:
        return True

    @abstractmethod
    def complete(self, messages: list[dict[str, str]]) -> str: ...


class SpeechSynth(ABC):
    name: str

    def available(self) -> bool:
        return True

    @abstractmethod
    def synthesize(self, text: str, *, voice: str, language: str, speed: float) -> AudioClip: ...


_REGISTRY: dict[str, dict[str, Callable[[], Any]]] = {stage: {} for stage in STAGES}


def register_provider(stage: str, name: str, factory: Callable[[], Any]) -> None:
    """Register (or replace) a provider factory; last writer wins so tests/users can override."""
    if stage not in _REGISTRY:
        raise ValueError(f"unknown stage {stage!r}")
    _REGISTRY[stage][name] = factory


def get_provider(stage: str, name: str) -> Any:
    try:
        return _REGISTRY[stage][name]()
    except KeyError:
        raise ProviderError(f"no {stage} provider named {name!r}") from None


def list_providers() -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for stage, entries in _REGISTRY.items():
        rows = []
        for name, factory in sorted(entries.items()):
            try:
                available = bool(factory().available())
            except Exception:  # health: allow BLE001 -- a broken third-party adapter must not hide the list
                available = False
            rows.append({"name": name, "available": available})
        out[stage] = rows
    return out


def _error_text(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"[:300]


# --- Saju Rai adapters -------------------------------------------------------


class HermesSTT(SpeechToText):
    name = DEFAULT_PROVIDER
    local_only = False

    def transcribe(self, audio: AudioClip, *, language: str) -> str:
        from tools import transcription_tools as stt

        suffix = _MIME_SUFFIX.get(audio.mime.split(";")[0].strip().lower(), ".webm")
        fd, path = tempfile.mkstemp(suffix=suffix, prefix="voice-studio-")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(audio.data)
            result = (stt.transcribe_audio_local_fallback(path) if self.local_only
                      else stt.transcribe_audio(path, source="voice_studio"))
        finally:
            Path(path).unlink(missing_ok=True)
        if not result.get("success"):
            raise ProviderError(str(result.get("error") or "transcription failed")[:300])
        return str(result.get("transcript") or "").strip()


class HermesLocalSTT(HermesSTT):
    name = LOCAL_PROVIDER
    local_only = True

    def available(self) -> bool:
        from tools import transcription_tools as stt
        return bool(stt._HAS_FASTER_WHISPER or stt._has_local_command())


class HermesChat(ChatModel):
    name = DEFAULT_PROVIDER

    def complete(self, messages: list[dict[str, str]]) -> str:
        from agent.auxiliary_client import call_llm, extract_content_or_reasoning

        response = call_llm(task="voice_studio", messages=messages, temperature=0.4,
                            max_tokens=400, timeout=60)
        return extract_content_or_reasoning(response).strip()


class HermesTTS(SpeechSynth):
    name = DEFAULT_PROVIDER
    forced_provider: str | None = None

    def synthesize(self, text: str, *, voice: str, language: str, speed: float) -> AudioClip:
        from tools.tts_tool import text_to_speech_tool

        out = Path(tempfile.mkdtemp(prefix="voice-studio-tts-"))
        target = out / "reply.mp3"
        try:
            envelope = json.loads(text_to_speech_tool(
                text, output_path=str(target), speed=speed if speed != 1.0 else None,
                provider=self.forced_provider, voice_id=voice or None))
            if not envelope.get("success"):
                raise ProviderError(str(envelope.get("error") or "speech synthesis failed")[:300])
            path = Path(envelope["file_path"])
            return AudioClip(path.read_bytes(), _SUFFIX_MIME.get(path.suffix.lower(), "audio/mpeg"))
        finally:
            for leftover in out.glob("*"):
                leftover.unlink(missing_ok=True)
            out.rmdir()


class HermesLocalTTS(HermesTTS):
    name = LOCAL_PROVIDER
    forced_provider = "piper"

    def available(self) -> bool:
        from tools.tts_tool import _check_piper_available
        return bool(_check_piper_available())


# --- Mock adapters (tests, demos, and a no-credentials smoke path) ------------


def silent_wav(seconds: float = 0.2, rate: int = 8000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<h", 0) * int(rate * seconds))
    return buf.getvalue()


class MockSTT(SpeechToText):
    """Returns ``transcript`` regardless of audio; the UI's text box also bypasses STT entirely."""
    name = "mock"

    def __init__(self, transcript: str = "Hello, can you help me?") -> None:
        self.transcript = transcript

    def transcribe(self, audio: AudioClip, *, language: str) -> str:
        return self.transcript


class MockChat(ChatModel):
    name = "mock"

    def complete(self, messages: list[dict[str, str]]) -> str:
        last = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        return f"You said: {last}"


class MockTTS(SpeechSynth):
    name = "mock"

    def synthesize(self, text: str, *, voice: str, language: str, speed: float) -> AudioClip:
        return AudioClip(silent_wav(), "audio/wav")


def _register_builtins() -> None:
    for stage, adapters in (("stt", (HermesSTT, HermesLocalSTT, MockSTT)),
                            ("llm", (HermesChat, MockChat)),
                            ("tts", (HermesTTS, HermesLocalTTS, MockTTS))):
        for cls in adapters:
            register_provider(stage, cls.name, cls)


_register_builtins()
