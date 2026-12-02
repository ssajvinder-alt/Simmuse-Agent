"""Delivery / read / reply analytics, computed from ``campaign_messages`` (fed by Meta webhooks)."""

from __future__ import annotations

from typing import Any

from plugins.whatsapp_marketing import contacts, store


def _rate(part: int, whole: int) -> float:
    return round(part / whole, 4) if whole else 0.0


def campaign_stats(campaign_id: int) -> dict[str, Any]:
    with store.connect() as conn:
        c = conn.execute(
            "SELECT COUNT(*) AS total, "
            "COALESCE(SUM(status='queued' OR status='sending'),0) AS queued, "
            "COALESCE(SUM(sent_at IS NOT NULL),0) AS sent, "
            "COALESCE(SUM(delivered_at IS NOT NULL OR read_at IS NOT NULL),0) AS delivered, "
            "COALESCE(SUM(read_at IS NOT NULL),0) AS read, "
            "COALESCE(SUM(replied_at IS NOT NULL),0) AS replied, "
            "COALESCE(SUM(status='failed'),0) AS failed, "
            "COALESCE(SUM(status='skipped'),0) AS skipped "
            "FROM campaign_messages WHERE campaign_id=?", (campaign_id,)).fetchone()
        errors = {r["error_code"] or "unknown": r["n"] for r in conn.execute(
            "SELECT error_code, COUNT(*) AS n FROM campaign_messages WHERE campaign_id=? AND status IN ('failed','skipped') "
            "GROUP BY error_code", (campaign_id,))}
        opt_outs = conn.execute(
            "SELECT COUNT(DISTINCT m.contact_id) FROM campaign_messages m JOIN consent_events e "
            "ON e.contact_id=m.contact_id AND e.event='opt_out' AND e.at >= m.sent_at "
            "WHERE m.campaign_id=? AND m.sent_at IS NOT NULL", (campaign_id,)).fetchone()[0]
        timeline = [{"hour": int(r["h"]), "sent": r["n"]} for r in conn.execute(
            "SELECT CAST(sent_at/3600 AS INTEGER)*3600 AS h, COUNT(*) AS n FROM campaign_messages "
            "WHERE campaign_id=? AND sent_at IS NOT NULL GROUP BY h ORDER BY h", (campaign_id,))]
    out = {k: int(c[k]) for k in c.keys()}
    out.update(opt_outs=opt_outs, errors=errors, timeline=timeline,
               delivery_rate=_rate(out["delivered"], out["sent"]), read_rate=_rate(out["read"], out["delivered"]),
               reply_rate=_rate(out["replied"], out["delivered"]), opt_out_rate=_rate(opt_outs, out["sent"]))
    return out


def overview() -> dict[str, Any]:
    with store.connect() as conn:
        t = conn.execute(
            "SELECT COALESCE(SUM(sent_at IS NOT NULL),0) AS sent, "
            "COALESCE(SUM(delivered_at IS NOT NULL OR read_at IS NOT NULL),0) AS delivered, "
            "COALESCE(SUM(read_at IS NOT NULL),0) AS read, COALESCE(SUM(replied_at IS NOT NULL),0) AS replied, "
            "COALESCE(SUM(status='failed'),0) AS failed FROM campaign_messages").fetchone()
        unread = conn.execute("SELECT COUNT(*) FROM inbox WHERE direction='in' AND is_read=0").fetchone()[0]
        active = conn.execute("SELECT COUNT(*) FROM campaigns WHERE status IN ('scheduled','running')").fetchone()[0]
    totals = {k: int(t[k]) for k in t.keys()}
    return {"contacts": contacts.summary(), "messages": totals, "unread_replies": unread, "active_campaigns": active,
            "delivery_rate": _rate(totals["delivered"], totals["sent"]), "read_rate": _rate(totals["read"], totals["delivered"]),
            "reply_rate": _rate(totals["replied"], totals["delivered"])}
