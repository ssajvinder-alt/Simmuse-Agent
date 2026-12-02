"""The ``whatsapp_marketing`` agent tool.

Drafting and reading only: the agent can draft templates and campaigns, preview audiences and read
analytics, but it cannot schedule or start a send. A person does that in the app (or with the CLI)
after reviewing the preview. That keeps a human decision between model output and real recipients.
"""

from __future__ import annotations

import json
from typing import Any

from plugins.whatsapp_marketing import analytics, campaigns, compliance, config, contacts, inbox, templates

ACTIONS = ("status", "templates", "template_draft", "template_submit", "template_sync", "audience_preview",
           "campaign_draft", "campaign_stats", "inbox")

SCHEMA = {
    "name": "whatsapp_marketing",
    "description": (
        "Draft and inspect WhatsApp marketing (official Business Cloud API). Actions: status; templates "
        "(list with Meta approval status); template_draft (save a template locally: name, language, category, "
        "body, optional header/footer/buttons/example_values); template_submit (send a draft to Meta for review); "
        "template_sync (refresh approval status); audience_preview (template_name, language, list_id/segment/params: "
        "counts and sample, opted-in contacts only); campaign_draft (same fields plus name; creates a DRAFT, never "
        "sends); campaign_stats (campaign_id); inbox (unread replies). Starting or scheduling a campaign is done by "
        "a person in the app, not by this tool. Contacts without recorded opt-in are never messageable."),
    "parameters": {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": list(ACTIONS)},
            "name": {"type": "string", "description": "Template or campaign name"},
            "template_name": {"type": "string"},
            "language": {"type": "string", "description": "Meta language code, e.g. en, en_US, hi"},
            "category": {"type": "string", "enum": list(templates.CATEGORIES)},
            "body": {"type": "string", "description": "Template body; variables as {{1}}, {{2}}"},
            "header": {"type": "string"},
            "footer": {"type": "string"},
            "buttons": {"type": "array", "items": {"type": "object"},
                        "description": "e.g. {type: URL|PHONE_NUMBER|QUICK_REPLY, text, url|phone_number}"},
            "example_values": {"type": "array", "items": {"type": "string"}},
            "list_id": {"type": "integer"},
            "segment": {"type": "object",
                        "description": "tags_any, tags_all, exclude_tags, attrs{key:value}, list_ids"},
            "params": {"type": "array", "items": {"type": "string"},
                       "description": "One per body variable; placeholders {name}, {phone}, {city|fallback}"},
            "campaign_id": {"type": "integer"},
        },
        "required": ["action"],
    },
}


def check_requirements() -> bool:
    return config.is_configured()


def _ok(**data: Any) -> str:
    return json.dumps({"success": True, **data})


def _status(a: dict) -> str:
    return _ok(contacts=contacts.summary(), overview=analytics.overview(),
               templates={t["name"]: t["status"] for t in templates.list_templates()}, configured=config.is_configured(),
               waba_configured=bool(config.credentials()["waba_id"]))


def _template_draft(a: dict) -> str:
    category = str(a.get("category") or "MARKETING").upper()
    comps = templates.build_components(a.get("body", ""), a.get("header", ""), a.get("footer", ""),
                                       a.get("buttons"), a.get("example_values"), category)
    return _ok(template=templates.save_draft(str(a.get("name", "")), str(a.get("language") or "en"), category, comps))


def _audience_preview(a: dict) -> str:
    return _ok(preview=campaigns.preview_spec(a.get("template_name", ""), a.get("language", "en"), a.get("list_id"),
                                              a.get("segment") or {}, a.get("params") or []))


def _campaign_draft(a: dict) -> str:
    c = campaigns.create(a.get("name", ""), a.get("template_name", ""), a.get("language", "en"), a.get("list_id"),
                         a.get("segment") or {}, a.get("params") or [])
    return _ok(campaign=c, note="Draft only. A person must review the preview and schedule it in the app.")


def _unread_inbox(a: dict) -> str:
    return _ok(threads=[t for t in inbox.threads(50) if t["unread"]])


_HANDLERS = {
    "status": _status,
    "templates": lambda a: _ok(templates=templates.list_templates()),
    "template_draft": _template_draft,
    "template_submit": lambda a: _ok(template=templates.submit(str(a.get("name", "")), str(a.get("language") or "en"))),
    "template_sync": lambda a: _ok(**templates.sync()),
    "audience_preview": _audience_preview,
    "campaign_draft": _campaign_draft,
    "campaign_stats": lambda a: _ok(stats=analytics.campaign_stats(int(a.get("campaign_id") or 0))),
    "inbox": _unread_inbox,
}


def handle(args: dict, **_kw: Any) -> str:
    action = (args or {}).get("action")
    handler = _HANDLERS.get(action)
    if handler is None:
        return json.dumps({"success": False, "error": f"unknown action {action!r}; use one of {', '.join(ACTIONS)}"})
    try:
        return handler(args)
    except (ValueError, compliance.SendBlocked, contacts.ConsentError) as exc:
        return json.dumps({"success": False, "error": str(exc)})
    except Exception as exc:  # health: allow BLE001 -- tool boundary: report the failure class, never a stack with secrets
        return json.dumps({"success": False, "error": f"{exc.__class__.__name__}: {str(exc)[:200]}"})
