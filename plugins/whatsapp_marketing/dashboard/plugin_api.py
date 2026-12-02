"""whatsapp-marketing dashboard API, mounted at /api/plugins/whatsapp-marketing/.

Thin wrappers over the plugin modules, so the desktop Studio screens, the CLI and the agent tool
share one set of rules (consent gate, 24h window, pacing).
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from agent.memory_provider import spawn_context_thread
from plugins.whatsapp_marketing import (
    analytics, campaigns, compliance, config, contacts, csv_import, graph, inbox, store, templates)

router = APIRouter()


@contextmanager
def _mapped_errors() -> Iterator[None]:
    try:
        yield
    except compliance.SendBlocked as exc:
        raise HTTPException(409, {"code": exc.code, "message": str(exc)})
    except graph.NotConfigured as exc:
        raise HTTPException(503, str(exc))
    except graph.GraphError as exc:
        raise HTTPException(502, f"WhatsApp Cloud API: {exc}")
    except (ValueError, contacts.ConsentError) as exc:
        raise HTTPException(400, str(exc))


class ContactIn(BaseModel):
    phone: str
    name: str = ""
    tags: list[str] = []


class OptInIn(BaseModel):
    phone: str
    source: str = Field(min_length=1, description="How the person agreed, e.g. 'website form'")
    evidence: str = ""
    reconsent: bool = False
    name: str = ""


class OptOutIn(BaseModel):
    phone: str
    evidence: str = ""


class ImportIn(BaseModel):
    csv: str
    consent_source: str = ""
    attest_consent: bool = False
    tags: list[str] = []
    list_name: str = ""


class ListIn(BaseModel):
    name: str


class MembersIn(BaseModel):
    contact_ids: list[int]


class TemplateIn(BaseModel):
    name: str
    language: str = "en"
    category: str = "MARKETING"
    body: str
    header: str = ""
    footer: str = ""
    buttons: list[dict[str, Any]] = []
    example_values: list[str] = []
    submit: bool = False


class CampaignIn(BaseModel):
    name: str
    template_name: str
    language: str = "en"
    list_id: Optional[int] = None
    segment: dict[str, Any] = {}
    params: list[str] = []


class ScheduleIn(BaseModel):
    at: Optional[float] = None


class ReplyIn(BaseModel):
    text: str


# --- overview / config ----------------------------------------------------------

@router.get("/overview")
def overview() -> dict[str, Any]:
    cfg = config.settings()
    creds = config.credentials()
    return {**analytics.overview(),
            "configured": config.is_configured(), "waba_configured": bool(creds["waba_id"]),
            "limits": {"rate_limit_per_second": cfg["rate_limit_per_second"], "daily_cap": cfg["daily_cap"],
                       "min_hours_between_marketing": cfg["min_hours_between_marketing"]}}


# --- contacts -----------------------------------------------------------------------

@router.get("/contacts")
def contacts_list(search: str = "", consent: str = "", tag: str = "", list_id: Optional[int] = None,
                  limit: int = 100, offset: int = 0) -> dict[str, Any]:
    return contacts.list_contacts(search, consent, tag, list_id, limit, offset)


@router.post("/contacts")
def contacts_create(body: ContactIn) -> dict[str, Any]:
    """Creates a contact with NO consent; record an opt-in separately."""
    with _mapped_errors():
        phone = contacts.normalize_phone(body.phone)
        if not phone:
            raise ValueError("invalid phone number")
        with store.connect() as conn:
            cid, _ = contacts.upsert_contact(conn, phone, body.name, body.tags)
        return contacts.get_contact(cid)  # type: ignore[return-value]


@router.post("/contacts/import")
def contacts_import(body: ImportIn) -> dict[str, Any]:
    with _mapped_errors():
        return csv_import.import_csv(body.csv, body.consent_source, body.attest_consent, body.tags, body.list_name)


@router.post("/contacts/opt-in")
def contacts_opt_in(body: OptInIn) -> dict[str, Any]:
    with _mapped_errors():
        return contacts.record_opt_in(body.phone, body.source, body.evidence, reconsent=body.reconsent, name=body.name)


@router.post("/contacts/opt-out")
def contacts_opt_out(body: OptOutIn) -> dict[str, Any]:
    with _mapped_errors():
        out = contacts.record_opt_out(body.phone, "manual", body.evidence)
        if out is None:
            raise ValueError("invalid phone number")
        return out


@router.get("/contacts/{contact_id}/consent")
def contacts_consent(contact_id: int) -> list[dict[str, Any]]:
    return contacts.consent_history(contact_id)


@router.delete("/contacts/{contact_id}")
def contacts_delete(contact_id: int) -> dict[str, bool]:
    contacts.delete_contact(contact_id)
    return {"ok": True}


# --- lists -------------------------------------------------------------------------

@router.get("/lists")
def lists_all() -> list[dict[str, Any]]:
    return contacts.get_lists()


@router.post("/lists")
def lists_create(body: ListIn) -> dict[str, Any]:
    with _mapped_errors():
        return contacts.create_list(body.name)


@router.post("/lists/{list_id}/members")
def lists_add(list_id: int, body: MembersIn) -> dict[str, int]:
    return {"added": contacts.add_to_list(list_id, body.contact_ids)}


@router.delete("/lists/{list_id}")
def lists_delete(list_id: int) -> dict[str, bool]:
    contacts.delete_list(list_id)
    return {"ok": True}


# --- templates ---------------------------------------------------------------------

@router.get("/templates")
def templates_all() -> list[dict[str, Any]]:
    return templates.list_templates()


@router.post("/templates")
def templates_create(body: TemplateIn) -> dict[str, Any]:
    with _mapped_errors():
        category = body.category.upper()
        comps = templates.build_components(body.body, body.header, body.footer, body.buttons, body.example_values, category)
        saved = templates.save_draft(body.name, body.language, category, comps)
        return templates.submit(body.name, body.language) if body.submit else saved


@router.post("/templates/sync")
def templates_sync() -> dict[str, int]:
    with _mapped_errors():
        return templates.sync()


@router.post("/templates/{name}/{language}/submit")
def templates_submit(name: str, language: str) -> dict[str, Any]:
    with _mapped_errors():
        return templates.submit(name, language)


@router.delete("/templates/{name}/{language}")
def templates_delete(name: str, language: str) -> dict[str, bool]:
    with _mapped_errors():
        templates.delete(name, language)
        return {"ok": True}


# --- campaigns ---------------------------------------------------------------------

@router.get("/campaigns")
def campaigns_all() -> list[dict[str, Any]]:
    return campaigns.list_campaigns()


@router.post("/campaigns/preview")
def campaigns_preview_spec(body: CampaignIn) -> dict[str, Any]:
    with _mapped_errors():
        return campaigns.preview_spec(body.template_name, body.language, body.list_id, body.segment, body.params)


@router.post("/campaigns")
def campaigns_create(body: CampaignIn) -> dict[str, Any]:
    with _mapped_errors():
        return campaigns.create(body.name, body.template_name, body.language, body.list_id, body.segment, body.params)


@router.put("/campaigns/{campaign_id}")
def campaigns_update(campaign_id: int, body: CampaignIn) -> dict[str, Any]:
    with _mapped_errors():
        return campaigns.update(campaign_id, **body.model_dump())


@router.get("/campaigns/{campaign_id}")
def campaigns_one(campaign_id: int) -> dict[str, Any]:
    c = campaigns.get(campaign_id)
    if c is None:
        raise HTTPException(404, "unknown campaign")
    return {**c, "stats": analytics.campaign_stats(campaign_id)}


@router.get("/campaigns/{campaign_id}/preview")
def campaigns_preview(campaign_id: int) -> dict[str, Any]:
    with _mapped_errors():
        return campaigns.preview(campaign_id)


@router.post("/campaigns/{campaign_id}/schedule")
def campaigns_schedule(campaign_id: int, body: ScheduleIn) -> dict[str, Any]:
    with _mapped_errors():
        return campaigns.schedule(campaign_id, body.at)


@router.post("/campaigns/{campaign_id}/{action}")
def campaigns_action(campaign_id: int, action: str) -> dict[str, Any]:
    handler = {"pause": campaigns.pause, "resume": campaigns.resume, "cancel": campaigns.cancel}.get(action)
    if handler is None:
        raise HTTPException(404, "unknown action")
    with _mapped_errors():
        return handler(campaign_id)


@router.delete("/campaigns/{campaign_id}")
def campaigns_delete(campaign_id: int) -> dict[str, bool]:
    with _mapped_errors():
        campaigns.delete(campaign_id)
        return {"ok": True}


@router.post("/tick")
def tick() -> dict[str, bool]:
    """Kick the sender in the background (the desktop app calls this while open; cron can call the
    CLI ``tick`` instead). A lease inside ``campaigns.tick`` keeps runs from overlapping."""
    spawn_context_thread(campaigns.tick, name="whatsapp-marketing-tick").start()
    return {"started": True}


# --- inbox -------------------------------------------------------------------------

@router.get("/inbox")
def inbox_threads() -> list[dict[str, Any]]:
    return inbox.threads()


@router.get("/inbox/{phone}")
def inbox_thread(phone: str) -> dict[str, Any]:
    inbox.mark_read(phone)
    return {"messages": inbox.thread(phone), "contact": contacts.get_contact_by_phone(phone)}


@router.post("/inbox/{phone}/reply")
def inbox_reply(phone: str, body: ReplyIn) -> dict[str, Any]:
    with _mapped_errors():
        return inbox.reply(phone, body.text)
