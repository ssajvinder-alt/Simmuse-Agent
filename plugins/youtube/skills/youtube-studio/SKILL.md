---
name: youtube-studio
description: Draft YouTube titles, descriptions and a content calendar.
version: 1.0.0
author: Saju Rai
license: MIT
metadata:
  hermes:
    tags: [youtube, content, calendar, seo]
    category: social-media
---

# YouTube Studio Skill

Turns channel data into publishable metadata and a posting plan: titles, descriptions, tags,
thumbnail text, a calendar and comment-reply drafts. It drafts and proposes; the owner approves
anything public. It never posts a comment reply itself.

## When to Use

- "Write a title and description for this video", "improve my last upload's SEO".
- "Plan my next month of videos", "what should I post this week".
- "Draft replies to my latest comments".
- Reviewing which videos worked and why, using analytics.

## Prerequisites

- The `youtube` plugin is enabled and an OAuth client is saved and signed in from the Studio page
  (`youtube_read action=status` reports `connected: true`). If not, tell the user to open Studio and
  connect; do not ask for credentials in chat.
- Toolset `youtube` provides `youtube_read`, `youtube_manage`, `youtube_draft_reply`, `youtube_calendar`.

## How to Run

1. `youtube_read action=status`, then `channel` for the niche, size and recent direction.
2. Pull evidence before writing: `videos` (recent uploads) and `analytics` (last 28 days,
   `dimensions=video`, `sort=-views`) so suggestions come from what this audience watched.
3. Draft, show the user, and only then write with `youtube_manage` or `youtube_calendar`.

## Quick Reference

| Goal | Calls |
|---|---|
| Top videos last 28 days | `youtube_read action=analytics dimensions=video sort=-views max_results=10` |
| Retitle / redescribe | `youtube_manage action=update_video video_id=... title=... description=...` |
| Schedule | `youtube_manage action=update_video video_id=... publish_at=2026-12-24T15:00:00Z` |
| Plan a month | `youtube_calendar action=add date=... title=... status=idea` (one per slot) |
| Reply drafts | `youtube_read action=comments`, then `youtube_draft_reply` per comment |

## Procedure

### Titles
- Offer 5 options of different angles (outcome, curiosity, how-to, list, contrarian), each under 60
  characters so nothing truncates, with the main keyword in the first half. Recommend one and say why.
- Do not promise what the video does not deliver; no all-caps shouting or fake urgency.

### Descriptions
- First two lines carry the hook and the keyword (that is what search results and the fold show).
- Then: what the viewer gets, chapters (`00:00 Intro` per line, first at 00:00, three or more), links the
  owner supplied, a single call to action. 3 to 8 hashtags at most, 5 to 12 tags.
- Read the existing description first (`youtube_read action=video`) and keep the owner's links and
  sponsor disclosures untouched.

### Thumbnail text
- At most 3 words, readable at phone size, not repeating the title. Suggest the idea; only the owner
  supplies the image, which `youtube_manage action=set_thumbnail` then uploads.

### Content calendar
- Read `youtube_calendar action=list` and the channel's actual cadence first; plan a rhythm the owner
  can keep (usually fewer, better videos). Mix: proven topics from analytics, series, and experiments.
- Each entry: working title, one-line pitch, planned date, tags, `status` idea. Schedule a real upload
  with `publish_at` only after the video exists and the owner agrees.
- Present the plan as a table before writing entries.

### Comment replies
- Read comments with `youtube_read action=comments`; skip spam and abuse (suggest the owner remove it
  in YouTube Studio). Draft short, specific, warm replies in the owner's voice with
  `youtube_draft_reply`, passing `author` and `original_text`. Tell the user the drafts wait in the
  Studio approval queue; you cannot publish them.

## Pitfalls

- API quota is 10,000 units/day; an upload costs 1,600 and each write 50. Batch work, avoid repeated
  full listings, and say so before bulk edits.
- `publish_at` forces `private` until it fires; do not combine it with `privacy_status`.
- New uploads default to `private`. Make a video public only on the owner's explicit instruction.
- Deleting a playlist or changing a public video's title is live immediately: confirm first.
- Analytics lags by about 2 days and small channels return sparse data; do not over-read it.

## Verification

- After `update_video`, re-read with `youtube_read action=video` and report the stored title and status.
- After `youtube_draft_reply`, `youtube_read action=replies reply_status=pending` lists the draft.
- After calendar writes, `youtube_calendar action=list` shows the entries in date order.
