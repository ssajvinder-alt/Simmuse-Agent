"""Behaviour settings (``whatsapp_marketing:`` in config.yaml) and credentials (``.env`` only).

Credentials reuse the WhatsApp Cloud adapter's variables so one Meta setup serves chat and
marketing; nothing here adds an environment variable.
"""

from __future__ import annotations

from typing import Any

from agent.secret_scope import get_secret

DEFAULTS: dict[str, Any] = {
    # Prefix for national-format numbers in CSV imports ("91" -> 9876543210 becomes 919876543210).
    "default_country_code": "",
    # Pacing. Meta's own per-number throughput is higher; stay well under it.
    "rate_limit_per_second": 10,
    # Hard stop for business-initiated template sends per rolling 24h. 250 matches the unverified
    # business messaging tier; raise it only after Meta raises your tier.
    "daily_cap": 250,
    # A contact never receives two campaign messages closer together than this.
    "min_hours_between_marketing": 24,
    # Campaign sends pause (not fail) inside this local-time window. Empty strings disable it.
    "quiet_hours": {"start": "21:00", "end": "09:00", "timezone": "UTC"},
    "opt_out_keywords": ["stop", "unsubscribe", "cancel", "end", "quit", "optout", "opt out", "stop all"],
    "opt_in_keywords": ["start", "subscribe", "unstop"],
    # Quick-reply button payload that templates ship for one-tap opt-out.
    "opt_out_button_payload": "STOP_PROMOTIONS",
    # Sent once, inside the 24h window the opt-out message opened. Empty string disables it.
    "opt_out_confirmation": ("You have been unsubscribed and will not receive further marketing messages. "
                             "Reply START to subscribe again."),
    "api_version": "v20.0",
    "request_timeout_seconds": 20,
}


def settings() -> dict[str, Any]:
    from hermes_cli.config import load_config_readonly
    try:
        user = (load_config_readonly() or {}).get("whatsapp_marketing") or {}
    except Exception:  # health: allow BLE001 -- unreadable config falls back to the safe defaults
        user = {}
    merged = dict(DEFAULTS)
    if isinstance(user, dict):
        for key, value in user.items():
            if key in DEFAULTS and value is not None:
                merged[key] = {**DEFAULTS[key], **value} if isinstance(DEFAULTS[key], dict) and isinstance(value, dict) else value
    return merged


def credentials() -> dict[str, str]:
    """Phone number id, access token and WABA id for the active profile ('' when unset)."""
    return {
        "phone_number_id": (get_secret("WHATSAPP_CLOUD_PHONE_NUMBER_ID") or "").strip(),
        "access_token": (get_secret("WHATSAPP_CLOUD_ACCESS_TOKEN") or "").strip(),
        "waba_id": (get_secret("WHATSAPP_CLOUD_WABA_ID") or "").strip(),
    }


def is_configured() -> bool:
    c = credentials()
    return bool(c["phone_number_id"] and c["access_token"])
