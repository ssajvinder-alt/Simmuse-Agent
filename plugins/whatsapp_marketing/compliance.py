"""The send gate. Nothing reaches the Graph API without a :class:`SendAuthorization` minted here.

Two kinds of outbound message, two rules (see website/docs/user-guide/features/whatsapp-marketing.md):

* ``template`` (business-initiated, any time): the contact must have recorded opt-in, must not have
  opted out, the template must be APPROVED, and the per-contact frequency cap must have elapsed.
* ``session`` (free-form text): only inside the 24-hour customer-service window that the contact's
  own last inbound message opened.

``GraphClient`` refuses to send without an authorization for the same recipient and kind, so a new
caller cannot bypass these rules by forgetting to check them.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from plugins.whatsapp_marketing import config, store

SESSION_WINDOW_SECONDS = 24 * 3600
AUTHORIZATION_TTL_SECONDS = 60

_MINT = object()


@dataclass(frozen=True)
class Decision:
    allowed: bool
    code: str = "ok"
    reason: str = ""


class SendAuthorization:
    """Proof that :func:`authorize_template` / :func:`authorize_session` allowed one send."""

    __slots__ = ("issued_at", "kind", "phone", "template")

    def __init__(self, mint: object, phone: str, kind: str, template: str = "") -> None:
        if mint is not _MINT:
            raise PermissionError("SendAuthorization can only be issued by the compliance gate")
        self.phone, self.kind, self.template, self.issued_at = phone, kind, template, store.now()

    def valid_for(self, phone: str, kind: str, template: str = "") -> bool:
        return (self.phone == phone and self.kind == kind and self.template == template
                and 0 <= store.now() - self.issued_at <= AUTHORIZATION_TTL_SECONDS)


class SendBlocked(Exception):
    """Raised by an ``authorize_*`` call; carries the machine-readable code."""

    def __init__(self, decision: Decision) -> None:
        super().__init__(decision.reason)
        self.code = decision.code
        self.decision = decision


def evaluate_template(contact: Optional[dict[str, Any]], template: Optional[dict[str, Any]],
                      now: Optional[float] = None, min_hours: Optional[float] = None) -> Decision:
    now = store.now() if now is None else now
    if contact is None:
        return Decision(False, "no_contact", "unknown contact")
    status = contact.get("consent_status")
    if status == "opted_out":
        return Decision(False, "opted_out", "contact opted out of marketing messages")
    if status != "opted_in" or not contact.get("consent_at") or not (contact.get("consent_source") or "").strip():
        return Decision(False, "no_consent", "no recorded opt-in for this contact")
    if template is None or template.get("status") != "APPROVED":
        return Decision(False, "template_not_approved", "template is not APPROVED by Meta")
    hours = config.settings()["min_hours_between_marketing"] if min_hours is None else min_hours
    last = contact.get("last_marketing_at")
    if last and hours and now - float(last) < float(hours) * 3600:
        return Decision(False, "frequency_cap", f"contact already messaged within {hours}h")
    return Decision(True)


def evaluate_session(contact: Optional[dict[str, Any]], now: Optional[float] = None) -> Decision:
    now = store.now() if now is None else now
    last = (contact or {}).get("last_inbound_at")
    if not last:
        return Decision(False, "no_session", "contact has not messaged you; only an approved template can start a chat")
    if now - float(last) > SESSION_WINDOW_SECONDS:
        return Decision(False, "window_closed", "24-hour customer-service window has closed; use a template")
    return Decision(True)


def authorize_template(contact: Optional[dict[str, Any]], template: Optional[dict[str, Any]],
                       now: Optional[float] = None) -> SendAuthorization:
    decision = evaluate_template(contact, template, now)
    if not decision.allowed:
        raise SendBlocked(decision)
    return SendAuthorization(_MINT, contact["phone"], "template", template["name"])  # type: ignore[index]


def authorize_session(contact: Optional[dict[str, Any]], now: Optional[float] = None) -> SendAuthorization:
    decision = evaluate_session(contact, now)
    if not decision.allowed:
        raise SendBlocked(decision)
    return SendAuthorization(_MINT, contact["phone"], "session")  # type: ignore[index]
