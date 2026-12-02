"""Telephony adapter seam. Interface plus an in-memory mock only: no carrier is integrated.

A real adapter (SIP/Twilio/etc.) would subclass :class:`TelephonyAdapter` and register itself in
:data:`ADAPTERS`. The contract bakes in the compliance rule that matters for calls: a call cannot
start until the recording notice and AI disclosure were announced to the callee.
"""

from __future__ import annotations

import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any, Callable


class TelephonyError(RuntimeError):
    pass


@dataclass
class CallRequest:
    agent_id: str
    to: str
    #: The adapter must play/announce ``definition.disclosure`` first; the caller attests it did.
    notice_announced: bool = False


@dataclass
class CallSession:
    call_id: str
    agent_id: str
    to: str
    status: str = "in-progress"  # in-progress | ended
    started_at: float = field(default_factory=time.time)
    ended_at: float | None = None
    transcript: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class TelephonyAdapter(ABC):
    name: str

    @abstractmethod
    def start_call(self, request: CallRequest) -> CallSession: ...

    @abstractmethod
    def end_call(self, call_id: str) -> CallSession: ...

    @abstractmethod
    def get_call(self, call_id: str) -> CallSession | None: ...

    @abstractmethod
    def deliver_utterance(self, call_id: str, text: str) -> str:
        """Feed one callee utterance (already transcribed) and return the agent's reply text."""


class MockTelephonyAdapter(TelephonyAdapter):
    """Simulated calls held in memory. ``responder`` produces replies (the pipeline in the API)."""

    name = "mock"

    def __init__(self, responder: Callable[[str, str], str] | None = None) -> None:
        self._calls: dict[str, CallSession] = {}
        self._responder = responder or (lambda agent_id, text: f"(mock agent {agent_id}) {text}")

    def start_call(self, request: CallRequest) -> CallSession:
        if not request.notice_announced:
            raise TelephonyError("recording notice and AI disclosure must be announced before the call starts")
        if not request.to.strip():
            raise TelephonyError("destination is required")
        session = CallSession(call_id=uuid.uuid4().hex[:12], agent_id=request.agent_id, to=request.to.strip())
        self._calls[session.call_id] = session
        return session

    def end_call(self, call_id: str) -> CallSession:
        session = self._require(call_id)
        session.status, session.ended_at = "ended", time.time()
        return session

    def get_call(self, call_id: str) -> CallSession | None:
        return self._calls.get(call_id)

    def deliver_utterance(self, call_id: str, text: str) -> str:
        session = self._require(call_id)
        if session.status != "in-progress":
            raise TelephonyError("call has ended")
        reply = self._responder(session.agent_id, text)
        session.transcript += [{"role": "user", "content": text}, {"role": "assistant", "content": reply}]
        return reply

    def _require(self, call_id: str) -> CallSession:
        session = self._calls.get(call_id)
        if session is None:
            raise TelephonyError("unknown call")
        return session


ADAPTERS: dict[str, Callable[[], TelephonyAdapter]] = {"mock": MockTelephonyAdapter}
