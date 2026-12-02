---
sidebar_position: 14
sidebar_label: "WhatsApp Marketing Policy"
title: "WhatsApp Marketing: Meta Policy and Compliance"
description: "What Meta's WhatsApp Business policies require for marketing messages, and how Saju Rai helps you meet them"
---

# WhatsApp Marketing: Meta Policy and Compliance

This page summarises the rules that apply when you message people on WhatsApp for marketing, and
how the [WhatsApp Marketing](./whatsapp-marketing.md) plugin supports them. It is a practical
summary, **not legal advice**. Meta's current terms are authoritative: the
*WhatsApp Business Messaging Policy*, the *WhatsApp Business Terms of Service*, and the
*Commerce Policy*. Laws on consent differ by country (for example GDPR and ePrivacy in the EU, TCPA
in the US, DPDP Act and TRAI rules in India, CASL in Canada). You are responsible for your use.

## 1. Opt-in is mandatory

Meta requires that you have **opt-in permission** before sending a person messages on WhatsApp.
The opt-in must:

- be given by the person, clearly, for **receiving messages from your business on WhatsApp** (a
  general "agree to terms" tick is not enough);
- state your **business name**;
- comply with applicable law;
- be collectable on your website, in an app, by SMS, in store, by phone, or by the person messaging you first.

You cannot buy, rent or scrape a list and message it. Numbers you merely hold (a purchased list,
a business card you scanned, a contact in a phone book) are not opted in.

**In Saju Rai:** every contact has a consent ledger (source, evidence, timestamp). The send gate
refuses any contact without a recorded opt-in, in code, on every path. CSV rows are never opted in
unless you name the source and attest. Keep your evidence (form screenshots, consent text,
timestamps): the evidence field exists for that.

## 2. Make opting out easy, and honour it immediately

People must be able to stop messages easily. Honour opt-outs promptly and do not message them again
for marketing unless they opt back in themselves. Meta also lets users block your business or tell
WhatsApp to stop marketing messages (you will see error 131050).

**In Saju Rai:** every marketing template ships with a `Stop promotions` quick-reply button
(one tap). `STOP`, `UNSUBSCRIBE`, `CANCEL`, `END`, `QUIT`, `OPT OUT` and Meta's 131050 all opt the
contact out at once, remove them from running campaigns, and a confirmation is sent. Opt-out is
permanent against imports and bulk edits.

## 3. Message templates

Business-initiated messages (anything you send outside the customer-service window) must use a
**pre-approved template**. Categories:

- **Marketing**: promotions, offers, announcements, invitations, anything that promotes your business.
- **Utility**: transactional updates the person requested (order, delivery, booking, account), with no promotion.
- **Authentication**: one-time passcodes.

Meta reviews templates and may re-categorise or reject them. Promotion inside a Utility template
gets it re-categorised as Marketing; do not disguise marketing as utility. Templates must not
contain prohibited content, misleading claims or requests for sensitive data.

**In Saju Rai:** templates are validated against Meta's format rules before submission, only
`APPROVED` templates can be scheduled, and status changes sync by webhook.

## 4. The 24-hour customer-service window

When a person messages you, a 24-hour window opens in which you can reply with **free-form** messages.
After 24 hours you can only send an approved template. A reply does not give you permission to send
marketing: the window is for conversation, not for broadcast.

**In Saju Rai:** the inbox only allows a free-form reply while the window is open (the gate checks
the contact's last inbound message time); after that it blocks the send and tells you to use a
template.

## 5. Quality, limits and pacing

- **Messaging limits**: unverified businesses start at 250 business-initiated conversations per
  rolling 24 hours; higher tiers (1K, 10K, 100K, unlimited) unlock with verification and good quality.
- **Quality rating**: driven by blocks, reports and negative feedback. A low rating can reduce your
  limit or restrict the number.
- **Frequency**: Meta may not deliver a marketing message to a person who has received several from
  other businesses recently (error 131049). Do not retry these.

**In Saju Rai:** `daily_cap` (default 250) hard-stops sends, `rate_limit_per_second` paces them,
`min_hours_between_marketing` limits per-contact frequency, and quiet hours defer sending outside
daytime. Failed deliveries are recorded with Meta's code and never auto-retried when permanent.

## 6. Content and commerce rules

Do not use WhatsApp to promote items Meta prohibits (for example illegal goods, tobacco, alcohol in
many regions, adult content, gambling in some regions, unsafe supplements, weapons, and others listed
in the Commerce Policy), or for spam, scams, harassment or deceptive content. Do not misrepresent
your business or send content you do not have rights to.

## 7. Data protection

Collect only what you need. Tell people how you will use their number. Honour access and deletion
requests: deleting a contact (API `DELETE /contacts/{id}`) erases their consent history and messages. If someone asks to
be forgotten **and never contacted again**, opt them out first, then keep the opted-out record. Do not share
numbers with others without consent.

## 8. Official API only

Use only Meta's WhatsApp Business Platform. Sending bulk messages with personal-number automation,
unofficial libraries (including the Baileys bridge) or scraped contacts breaches WhatsApp's terms and
risks a permanent ban. This plugin never uses them.

## Pre-send checklist

- Every contact has a recorded opt-in with a source you can show.
- Your opt-in text names your business and says it is for WhatsApp messages.
- The template is approved, honest, and is in the right category.
- The preview count matches who you expect; excluded contacts are explained.
- The daily cap matches your Meta tier.
- Someone monitors the inbox and opt-outs after sending.
