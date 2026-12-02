---
sidebar_position: 13
sidebar_label: "WhatsApp Marketing"
title: "WhatsApp Marketing"
description: "Consent-first WhatsApp campaigns over Meta's official Business Cloud API: contacts, templates, campaigns, analytics and a reply inbox"
---

# WhatsApp Marketing

The bundled `whatsapp-marketing` plugin turns Saju Rai into a consent-first WhatsApp marketing
tool. It uses **only Meta's official WhatsApp Business Cloud API**: no unofficial clients, no
scraping, no personal-number automation.

What you get:

- **Contacts and lists** with CSV import and a full, append-only **consent ledger**.
- **Opt-in tracking and one-tap opt-out** (a `Stop promotions` button on every marketing template,
  plus `STOP` and similar keywords).
- **Template management**: draft, validate, submit to Meta, and follow approval status.
- **Campaign builder** with segmentation, scheduling, pacing, a daily cap, and delivery / read / reply analytics.
- **Reply inbox** with the 24-hour window enforced.
- An **agent skill** that drafts templates and campaign copy (the agent can draft, never send).
- A **WhatsApp Studio** screen in the desktop app (route `/studio/whatsapp`; command palette: "Open WhatsApp Marketing").

Read the [Meta policy and compliance guide](./whatsapp-marketing-policy.md) before your first send.

## The compliance rules, enforced in code

These are not settings. They are checks every send path goes through.

| Rule | Where it is enforced |
|---|---|
| A contact is messageable only with a **recorded opt-in** (source and timestamp). No record, no send. | `compliance.authorize_template`, called for every message, re-read from the database at send time |
| An **opt-out is sticky**: CSV imports and bulk edits cannot undo it; only the contact's own `START` or an explicitly evidenced re-consent can. | `contacts._apply_opt_in` |
| Only **APPROVED** templates can be sent. | the gate, plus campaign scheduling |
| Free-form text only inside the **24-hour window** that the contact's own last message opened. Outside it, only an approved template can start a chat. | `compliance.authorize_session` |
| One marketing message per contact per `min_hours_between_marketing` (default 24h). | the gate and the audience preview |
| The Graph API client **refuses to send** without a short-lived, recipient-bound authorization that only the gate can mint. | `graph.GraphClient._send` |
| The agent tool can draft and read, but **cannot schedule or start** a send. | `tools.py` has no such action |

## Setup

1. Enable the plugin in `config.yaml`:

   ```yaml
   plugins:
     enabled:
       - whatsapp-marketing
   ```

2. Add credentials to `.env` (the same variables as the [WhatsApp Cloud adapter](../messaging/whatsapp-cloud.md), so one Meta setup serves chat and marketing):

   | Variable | Needed for |
   |---|---|
   | `WHATSAPP_CLOUD_PHONE_NUMBER_ID` | sending |
   | `WHATSAPP_CLOUD_ACCESS_TOKEN` | all API calls (a System User permanent token with `whatsapp_business_messaging` and `whatsapp_business_management`) |
   | `WHATSAPP_CLOUD_WABA_ID` | creating and syncing templates |
   | `WHATSAPP_CLOUD_APP_SECRET`, `WHATSAPP_CLOUD_VERIFY_TOKEN` | the webhook (delivery receipts, replies, opt-outs) |

3. Run the WhatsApp Cloud gateway adapter and point Meta's webhook at it. Subscribe the webhook to
   the **`messages`** and **`message_template_status_update`** fields. The adapter owns the signed
   endpoint and hands every event to this plugin; without it there are no delivery receipts,
   replies or opt-out handling.

4. Restart, then open **WhatsApp Studio** in the desktop app.

:::caution The inbox shows every message to your business number
If the same number also runs the agent chat bot, both see inbound messages. An opt-out keyword
from a known marketing contact is consumed by the plugin and not answered by the agent.
:::

## Contacts, consent and CSV import

Columns (case-insensitive): `phone` (aliases `mobile`, `whatsapp`, `number`), `name`, `tags`
(comma, semicolon or pipe separated), `opt_in` (`yes`/`true`/`1`), `consent_source`,
`consent_date` (ISO), `consent_evidence`. Any other column becomes a custom attribute you can use
as a template variable.

A row is **opted in only if** its `opt_in` cell is truthy **and** it names where the person agreed:
its own `consent_source`, or an import-level source you attest to (`--attest-consent` in the CLI,
the checkbox in the app). Everything else imports as a contact with **no consent**, stored but
never messaged.

```
phone,name,tags,opt_in,consent_source,consent_date,city
919876543210,Asha,vip;delhi,yes,Website signup form,2026-01-05,Delhi
919876543211,Ravi,,,,,Pune
```

Phone numbers are normalised to digits-only E.164. Set `default_country_code` to accept national
numbers. Invalid and duplicate rows are reported, not silently dropped.

```
hermes whatsapp-marketing import contacts.csv --consent-source "Website form" --attest-consent --list "Newsletter"
```

### Opt-in, opt-out, re-subscribe

- **Opt-in** is recorded with a source and optional evidence (form id, link, note) from the app, CSV or API.
- **Opt-out** happens when a contact taps the `Stop promotions` button, sends `STOP`, `UNSUBSCRIBE`,
  `CANCEL`, `END`, `QUIT`, `OPT OUT` (configurable), or when Meta reports error 131050 (the user chose
  to stop marketing messages from you). It is applied immediately, a confirmation is sent inside the
  window it just opened, and the contact leaves every campaign, including ones already running.
- **Re-subscribe**: only a previously opted-out contact's own `START`, or an evidenced manual
  re-consent, restores consent.

## Templates

Create a template in Studio or with the agent skill. Locally it is a `DRAFT`; **Submit to Meta**
sends it for review (minutes to a day). Status updates arrive by webhook, or press **Sync from Meta**.
Statuses: `PENDING`, `APPROVED`, `REJECTED` (with Meta's reason), `PAUSED`, `DISABLED`.

Validation mirrors Meta's rules: lowercase name with digits and underscores; body at most 1024
characters; variables numbered `{{1}}`, `{{2}}` without gaps, not first or last, with example
values; header and footer at most 60 characters; at most 10 buttons. **Marketing templates
automatically gain a `Stop promotions` quick-reply button** (and validation fails without one), so
every promotion carries a one-tap opt-out. Approved templates cannot be edited; save a new name.

## Campaigns

1. Choose an **approved** template.
2. Choose the audience: all opted-in contacts, a list, and/or a segment (any-of tags, exclude tags,
   an attribute equals a value). Non-consented contacts never appear in the count; the preview shows
   how many were excluded and why (no consent, opted out, messaged too recently).
3. Fill the template variables, one per line: `{name}`, `{phone}`, `{city}`, with a fallback after a
   pipe: `{name|there}`. A contact whose value is empty with no fallback is skipped.
4. **Preview**, create the draft, then **Start now** or **Schedule**.

While sending, every message is individually re-checked against current consent. Pause, resume and
cancel are immediate.

### Pacing and limits

| Setting | Default | Meaning |
|---|---|---|
| `rate_limit_per_second` | 10 | messages per second |
| `daily_cap` | 250 | business-initiated sends per rolling 24h |
| `min_hours_between_marketing` | 24 | minimum gap per contact |
| `quiet_hours` | 21:00 to 09:00 UTC | sending pauses, then resumes |

The default `daily_cap` matches Meta's lowest business messaging tier. Raise it only after Meta
raises your tier; exceeding it fails sends and harms your quality rating. A campaign larger than the
cap continues on the following days.

### Who drives the sender

`hermes whatsapp-marketing tick` sends due messages, paced, for up to 45 seconds, holding a lease so
overlapping runs are safe. Schedule it every minute in cron or a Saju Rai cron job for unattended
sending. The desktop app also calls it every 20 seconds while the Campaigns tab is open and a campaign is active.

## Analytics

Per campaign: audience, sent, delivered, read, replied, failed, skipped, opt-outs, delivery /
read / reply / opt-out rates, failures by Meta error code, and an hourly send timeline. Status
receipts only move forward (a late `delivered` never downgrades `read`). A reply within 7 days of a
send is attributed to that campaign. Watch the opt-out rate: sustained high opt-outs and blocks
lower your number's quality rating.

## Configuration (`config.yaml`)

```yaml
whatsapp_marketing:
  default_country_code: "91"
  rate_limit_per_second: 10
  daily_cap: 250
  min_hours_between_marketing: 24
  quiet_hours: {start: "21:00", end: "09:00", timezone: "Asia/Kolkata"}
  opt_out_keywords: [stop, unsubscribe, cancel, end, quit, optout, "opt out", "stop all"]
  opt_in_keywords: [start, subscribe, unstop]
  opt_out_button_payload: STOP_PROMOTIONS
  opt_out_confirmation: "You have been unsubscribed. Reply START to subscribe again."
  api_version: v20.0
```

Credentials live only in `.env`. Data lives per profile in `<HERMES_HOME>/whatsapp_marketing/marketing.db`.

## The agent skill and tool

Install the skill with `hermes skills install official/communication/whatsapp-marketing`. The
`whatsapp_marketing` tool (visible only when credentials are set) offers `status`, `templates`,
`template_draft`, `template_submit`, `template_sync`, `audience_preview`, `campaign_draft`,
`campaign_stats` and `inbox`. It drafts and reads; **a person starts every send**.

## Troubleshooting

- **Nothing shows in Studio**: the plugin is not in `plugins.enabled`, or the backend is not running.
- **Template stays `PENDING`**: Meta review; check the webhook is subscribed to `message_template_status_update`, or press Sync.
- **No delivery or read data**: the Cloud adapter webhook is not receiving events (check `WHATSAPP_CLOUD_APP_SECRET` and the public URL).
- **Sends stop with `daily_cap`**: working as intended; they resume as the 24h window rolls.
- **Error 131049 / 131026**: Meta declined delivery (ecosystem engagement limit or an unreachable number); the message is marked failed and not retried.
