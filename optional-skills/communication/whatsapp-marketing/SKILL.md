---
name: whatsapp-marketing
description: "Draft WhatsApp templates and campaign copy."
platforms: [linux, macos, windows]
version: 1.0.0
author: Saju Rai
license: MIT
category: communication
metadata:
  hermes:
    tags: [whatsapp, marketing, templates, campaigns]
    related_skills: []
---

# WhatsApp Marketing Skill

Writes Meta-compliant message templates and campaign plans for the consent-first WhatsApp
marketing plugin, using the `whatsapp_marketing` tool. It drafts and analyses; it never starts a
send. A person reviews the audience preview and schedules the campaign in the Studio app.

## When to Use

- The user wants a WhatsApp template (offer, reminder, back-in-stock, event invite) written or fixed.
- The user wants a campaign planned: audience, copy, variables, timing, follow-up.
- A template was rejected and needs rewriting, or campaign results need explaining.

Do NOT use for one-to-one customer chat (the WhatsApp gateway handles that) or to message anyone
who has not opted in.

## Prerequisites

- The `whatsapp-marketing` plugin is enabled (`plugins.enabled` in config.yaml).
- `.env` holds `WHATSAPP_CLOUD_PHONE_NUMBER_ID`, `WHATSAPP_CLOUD_ACCESS_TOKEN` and
  `WHATSAPP_CLOUD_WABA_ID` (the `whatsapp_marketing` tool is hidden until they are set).
- Contacts carry recorded opt-in. Check `whatsapp_marketing` action `status` for the counts.

## How to Run

Call `whatsapp_marketing` with an `action`: `status`, `templates`, `template_draft`,
`template_submit`, `template_sync`, `audience_preview`, `campaign_draft`, `campaign_stats`, `inbox`.

## Quick Reference

- Template name: lowercase letters, digits, underscores. Language: `en`, `en_US`, `hi`.
- Body: at most 1024 characters; variables `{{1}}`, `{{2}}` in order; never first or last;
  every variable needs an example value. Header and footer: at most 60 characters.
- Categories: MARKETING (promotions, offers), UTILITY (order, booking, account updates, no promotion),
  AUTHENTICATION (codes). Mislabelling a promotion as UTILITY gets templates rejected or re-categorised.
- MARKETING drafts automatically gain a "Stop promotions" quick-reply button. Keep it.
- Campaign `params` fill body variables per contact: `{name}`, `{phone}`, `{city|there}` (fallback after `|`).

## Procedure

1. Run `status`, then `templates` to see what exists and what Meta has approved.
2. Ask for the goal, audience, offer, deadline and brand tone if missing. Never invent prices or dates.
3. Write the template: one clear message, benefit first, one call to action, under about 500
   characters. Put personalisation in `{{1}}`; add a footer such as "Reply STOP to opt out".
4. Save it with `template_draft`. Show the user the final text and variables. Submit to Meta with
   `template_submit` only after they approve the wording; approval takes minutes to a day.
5. Plan the campaign: segment by tags or attributes, `audience_preview` to show how many opted-in
   contacts match and how many are excluded (no consent, opted out, contacted too recently).
6. Create the draft with `campaign_draft`, then hand over: tell the user to review the preview and
   schedule it in Studio. Suggest sending during local daytime and staying under the daily cap.
7. After sending, use `campaign_stats` and `inbox` to report delivery, read and reply rates, opt-outs
   and failures, and propose one concrete improvement.

## Pitfalls

- Never promise delivery to someone without opt-in; the plugin blocks them and the preview shows the count.
- Do not add urgency tricks, misleading claims, or content Meta prohibits (see the policy page in the docs).
- A high opt-out rate (over about 2 percent) or many blocks lowers the number's quality rating; shorten
  the cadence rather than adding more messages.
- Templates cannot be edited once submitted; fix a rejection by saving a new draft.
- Free-form text only works inside the 24-hour window after the contact wrote to you.

## Verification

- `template_draft` returns `success: true` and status `DRAFT`; `template_sync` later shows `APPROVED`.
- `audience_preview` eligible count equals the number of opted-in contacts you expect.
- `campaign_stats` sent count matches the preview once the campaign completes.
