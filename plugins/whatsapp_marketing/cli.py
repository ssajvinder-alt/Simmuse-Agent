"""``whatsapp-marketing`` CLI: import, template sync, campaign control, ``tick`` (for cron)."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Callable

from plugins.whatsapp_marketing import analytics, campaigns, contacts, csv_import, templates


def register_cli(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="wm_cmd")
    imp = sub.add_parser("import", help="Import contacts from a CSV file")
    imp.add_argument("file")
    imp.add_argument("--consent-source", default="", help="Where rows marked opt_in agreed, e.g. 'website form 2026-01'")
    imp.add_argument("--attest-consent", action="store_true",
                     help="I attest every row with opt_in=yes really agreed through --consent-source")
    imp.add_argument("--list", dest="list_name", default="", help="Add the contacts to this list (created if new)")
    imp.add_argument("--tags", default="")
    sub.add_parser("sync-templates", help="Refresh template approval status from Meta")
    sub.add_parser("tick", help="Send due campaign messages (run from cron every minute)")
    sub.add_parser("overview", help="Contacts, delivery and reply totals")
    out = sub.add_parser("opt-out", help="Record an opt-out for a phone number")
    out.add_argument("phone")
    camp = sub.add_parser("campaign", help="Control a campaign")
    camp.add_argument("action", choices=["list", "preview", "start", "schedule", "pause", "resume", "cancel", "stats"])
    camp.add_argument("campaign_id", nargs="?", type=int)
    camp.add_argument("--at", help="ISO local time for 'schedule', e.g. 2026-12-05T10:00")


def _print(data: object) -> None:
    print(json.dumps(data, indent=2, default=str))


def _import(args: argparse.Namespace) -> None:
    text = Path(args.file).expanduser().read_text(encoding="utf-8-sig")
    _print(csv_import.import_csv(text, args.consent_source, args.attest_consent, args.tags, args.list_name))


_COMMANDS: dict[str, Callable[[argparse.Namespace], None]] = {
    "import": _import,
    "sync-templates": lambda args: _print(templates.sync()),
    "tick": lambda args: _print(campaigns.tick()),
    "overview": lambda args: _print(analytics.overview()),
    "opt-out": lambda args: _print(contacts.record_opt_out(args.phone, "manual_cli")),
    "campaign": lambda args: _campaign(args),
}


def wm_command(args: argparse.Namespace) -> None:
    handler = _COMMANDS.get(getattr(args, "wm_cmd", None) or "")
    if handler is None:
        print("usage: whatsapp-marketing {" + ",".join(_COMMANDS) + "} ...")
        return
    handler(args)


def _campaign(args: argparse.Namespace) -> None:
    if args.action == "list":
        return _print([{k: c[k] for k in ("id", "name", "status", "template_name")} for c in campaigns.list_campaigns()])
    if args.campaign_id is None:
        raise SystemExit("campaign_id required")
    cid = args.campaign_id
    if args.action == "schedule":
        if not args.at:
            raise SystemExit("--at required")
        return _print(campaigns.schedule(cid, datetime.fromisoformat(args.at).timestamp()))
    handler = {"preview": campaigns.preview, "start": campaigns.schedule, "pause": campaigns.pause,
               "resume": campaigns.resume, "cancel": campaigns.cancel, "stats": analytics.campaign_stats}[args.action]
    _print(handler(cid))
