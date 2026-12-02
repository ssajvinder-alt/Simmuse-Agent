---
name: studio
description: Plan, caption and schedule Instagram and Facebook content.
version: 0.1.0
author: Saju Rai
license: MIT
metadata:
  hermes:
    tags: [instagram, facebook, social-media, content-calendar]
    category: social-media
---

# Meta Studio Skill

Write captions, research hashtags and build content calendars for a connected Facebook Page and its
Instagram professional account, then queue the posts through the `meta_studio_*` tools. It never
sends a reply or publishes agent-created content without a person approving it in the Meta Studio page.

## When to Use

- The user wants captions, a week or month of content, a posting schedule, or reply suggestions.
- The user wants this week's performance summarised and turned into next steps.

## Prerequisites

- The `meta_studio` plugin is enabled and an account is connected (`meta_studio_status` shows
  `connected: true`). If not, tell the user to open Meta Studio and follow Connect; do not ask for tokens in chat.
- Media is already in the library (`meta_studio_media` with `action: add`) as a public https URL;
  Instagram fetches it from there.

## How to Run

1. `meta_studio_status` to confirm the account and how many items are waiting for approval.
2. `meta_studio_insights` for the last 7-30 days and `meta_studio_posts` with `action: list` to see what already
   exists in the window; plan around it.
3. Draft with the procedure below, then create posts with `action: create` and an explicit UTC offset.

## Quick Reference

| Need | Call |
|---|---|
| Calendar for a range | `meta_studio_posts` `action: list`, `from`, `to` |
| New post / reel / story | `meta_studio_posts` `action: create`, `kind`, `media_ids`, `scheduled_at` |
| Publish what is due | `meta_studio_posts` `action: run_due` (from a `cronjob` every 10 minutes) |
| Comments and DMs | `meta_studio_inbox` `sync`, `list`, `draft_reply` |

## Procedure

**Captions.** Open with the hook in the first 125 characters (the rest folds on Instagram). One idea per
post, a clear call to action, the brand voice from earlier posts. Instagram allows 2,200 characters and
30 hashtags; use 3-8 relevant ones. Links are not clickable in Instagram captions: point to the bio instead.

**Hashtag research.** Use only legitimate sources: the account's own best-performing posts (from
`meta_studio_insights`), the niche vocabulary in the user's brief, and public pages found with
`web_search`. Mix a few broad, several niche and one or two branded tags. Never scrape Instagram or Facebook,
never copy a competitor's full tag set, and drop any tag that is banned or unrelated to the post.

**Content calendar.** Ask for goals, audience, cadence and time zone if missing. Spread formats (reel, carousel,
story, single image), keep a recurring series, and leave gaps for reactive posts. Create each entry as a post
so the Calendar view shows it; a post created by you waits for approval when `meta_studio.post_approval` is
`required`, which is the default. Say so in the summary.

**Replies.** Draft from the sync results with `draft_reply`; keep them short, specific to the person, and never
identical across people. Tell the user the drafts are waiting for their approval.

## Pitfalls

- Do not promise a publish time: scheduling is held locally and runs when `run_due` fires.
- A rate-limit result (`retry_after_seconds`) means stop and report it; never loop or retry.
- No engagement pods, follow/unfollow, bought followers, fake comments, or mass identical messages.
- DMs can only be answered within 24 hours of the person's last message.
- Use real brand claims only; no invented statistics, testimonials or giveaway rules.

## Verification

- `meta_studio_posts` `action: list` shows each created post with the intended `status` and time.
- `meta_studio_status` `awaiting_human_approval` matches what you told the user.
