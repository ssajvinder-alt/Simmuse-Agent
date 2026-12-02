---
sidebar_position: 14
title: "Meta Studio (Instagram and Facebook)"
description: "Schedule posts, reels and stories, review comments and DMs, and read insights for Facebook Pages and Instagram professional accounts through the official Meta Graph API."
---

# Meta Studio (Instagram and Facebook Pages)

Meta Studio lets Saju Rai manage a Facebook Page and its linked Instagram professional account
through the **official Meta Graph API** and your own Meta app. The agent can plan content, write
captions, queue posts and draft replies; a person approves anything that goes out as a reply.

It ships as the bundled, opt-in `meta_studio` plugin, with a **Meta Studio** page in the desktop app.

## What it does

| Area | What you get |
|---|---|
| Connect | Facebook Login (OAuth) for Pages and the Instagram professional accounts linked to them |
| Publish | Facebook posts, photos, videos, reels and stories; Instagram images, carousels, reels and stories |
| Schedule | A content calendar; due posts are published by a cron job or by the desktop page while it is open |
| Media library | Public https media URLs and local files, reused across posts |
| Inbox | Comments and DMs for both platforms, synced on demand, with reply drafts |
| Insights | Page, Instagram account and per-post numbers; metric names are configurable |
| Skill | `meta_studio:studio` for caption writing, hashtag research and content calendars |

## What it will not do

Meta Studio is built to stay inside Meta's Platform Terms and Instagram's rules:

- **Official API only.** No scraping, no browser automation of instagram.com or facebook.com, no unofficial endpoints.
- **No fake engagement.** No follow/unfollow loops, no automated likes, no generated comments on other people's posts, no engagement pods.
- **Replies need a person.** The agent can sync and *draft* replies. It has no tool to approve or send one. A person clicks *Approve and send* in the desktop page, on the exact text shown (edits are allowed).
- **Agent-made posts wait for approval** by default (`meta_studio.post_approval: required`).
- **Guard rails on sending:** an hourly reply cap, a refusal to send the same text to several different people, and Meta's 24-hour DM window are enforced locally before any request is made.
- **Rate limits are respected.** Meta's usage headers are read; at about 85% of a budget, or on any throttling error, calls stop for a cooldown (shown in the page) instead of retrying. Instagram's 24-hour publishing quota is checked before each publish.

## Architecture

```
agent tools (meta_studio_*) ──┐
                              ├── plugins/meta_studio ── Meta Graph API (official)
desktop Meta Studio page ─────┘   (REST: /api/plugins/meta_studio)
```

- Tokens: `META_APP_ID`, `META_APP_SECRET` and the long-lived `META_USER_ACCESS_TOKEN` live in `.env` only. Page tokens are derived from it at runtime and held in memory.
- State (accounts without tokens, media, posts, inbox, replies, an audit log) is one SQLite file at `<HERMES_HOME>/meta_studio/studio.db`, per profile.
- Behaviour is in `config.yaml` under `meta_studio:` (below). There are no new `HERMES_*` environment variables.

## Setup

### 1. Accounts you need

- A Facebook Page you administer.
- An Instagram **professional** account (Business or Creator) linked to that Page (Instagram app: Settings, Account type and tools, then Page link).
- A Meta developer account at developers.facebook.com, and (recommended) a Meta Business portfolio that owns the Page and Instagram account.

### 2. Create the Meta app

1. In the Meta App Dashboard create an app of type **Business**.
2. Add the **Facebook Login** product (or *Facebook Login for Business*) and the **Instagram** product (*Instagram API with Facebook Login*).
3. Under Facebook Login, Settings, add a **Valid OAuth Redirect URI**. A live app needs an `https://` URL you control; apps in development mode may use `http://localhost`. The page that URL serves does not have to do anything: after approval Meta redirects the browser there with `?code=...&state=...` in the address bar, and you paste that address back into the desktop page. You can also point it at `https://<your-host>/api/plugins/meta_studio/oauth/callback` if your dashboard is reachable there.
4. Copy the **App ID** and **App Secret** (App settings, Basic). Set a **Privacy Policy URL**, a **Data Deletion** instructions URL or callback, an app icon and a category; Meta requires them before the app can go live.

### 3. Configure Saju Rai

Secrets go in `.env`:

```bash
META_APP_ID=1234567890
META_APP_SECRET=...
```

Behaviour goes in `config.yaml`:

```yaml
meta_studio:
  oauth_redirect_uri: https://example.com/meta/callback   # must match the app exactly
  graph_version: v23.0            # bump when Meta retires a version
  post_approval: required         # required | off  (agent-made posts need a person)
  max_publishes_per_day: 25       # local cap; Instagram's own limit is 100 per 24h
  max_replies_per_hour: 20
  dm_window_hours: 24
  media_public_base_url: ""       # where your local media files are served from (https)
  insights:                       # metric names change between Graph versions
    instagram_account: [reach, views, accounts_engaged, total_interactions]
```

Enable the plugin and restart the agent or gateway:

```bash
hermes plugins enable meta_studio
```

### 4. Connect

Open **Meta Studio** in the desktop app, choose **Open Facebook Login**, approve the Pages and Instagram permissions, and paste the address you land on. Accounts appear on the Account tab. Until the app passes review (below) only people with a role on the app (admin, developer, tester) can complete this step.

### 5. Publish due posts

Instagram has no native scheduling, so scheduled posts are held locally and published when `run_due` fires:

- while the desktop page is open, it runs every minute; and/or
- create a cron job so it works with the app closed, for example: *every 10 minutes call `meta_studio_posts` with `action: run_due`*.

Only approved posts whose time has come are published, and the run stops at the first rate limit.

### Media must be reachable by Meta

Instagram fetches images and videos from a **public https URL** itself. Register media by URL, or set `meta_studio.media_public_base_url` to a host that serves your local files (the library copies local files into `<HERMES_HOME>/meta_studio/media/`; you serve that folder). Publishing refuses media with no public URL and says why.

## Meta App Review: what you must do

While the app is in **Development** mode, everything works for people with a role on the app, which is enough to run this for your own accounts. To use it with accounts you do not control, or to put the app **Live**, Meta requires the steps below. Meta changes names and requirements often, so treat this as a checklist and confirm each item in the App Dashboard, which is authoritative.

1. **Business verification.** Verify your business in Meta Business Settings (Security Center). Advanced Access to most permissions requires it.
2. **App basics.** Privacy Policy URL, Terms (if any), Data Deletion instructions or callback URL, app icon, category, contact email.
3. **Data Use Checkup.** Complete Meta's annual Data Use Checkup for the app.
4. **Request Advanced Access** (App Review, Permissions and Features) for each permission the plugin requests. For every one, Meta asks you to explain the use case and upload a **screencast** of the permission in use, following their instructions:

   | Permission | Used for |
   |---|---|
   | `pages_show_list` | Listing the Pages you manage |
   | `pages_read_engagement` | Reading Page posts and comments for the inbox |
   | `pages_manage_posts` | Publishing posts, photos, videos, reels and stories to a Page |
   | `pages_manage_engagement` | Replying to Page comments |
   | `pages_messaging` | Replying to Messenger and Instagram DMs within the 24h window |
   | `read_insights` | Page insights |
   | `business_management` | Accessing Pages owned by a business portfolio |
   | `instagram_basic` | Reading the linked Instagram account and media |
   | `instagram_content_publish` | Publishing Instagram posts, reels and stories |
   | `instagram_manage_comments` | Reading and replying to Instagram comments |
   | `instagram_manage_messages` | Instagram DMs |
   | `instagram_manage_insights` | Instagram account and media insights |

   Request only what you will use. If you do not need DMs, remove `pages_messaging` and `instagram_manage_messages` from `meta_studio.scopes` and from the request.
5. **Record the screencasts** with Saju Rai: connect an account through Facebook Login, create and approve a post, publish it, sync the inbox and approve and send a reply (this shows the human-in-the-loop step reviewers look for), and open Insights. Show the permission prompts.
6. **Messaging features** (`pages_messaging`, `instagram_manage_messages`) are reviewed more strictly. Explain that every reply is human-approved and sent only within 24 hours of the person's message.
7. **Switch the app to Live** after approval.
8. **Reconnect** in Saju Rai so the long-lived token carries the approved scopes. Long-lived user tokens last about 60 days; Page tokens derived from them do not expire while the user token is valid, so reconnect when the page shows an authentication error.

Reviews can take days and are sometimes rejected with questions; reply in the review thread with the requested clarification or an improved screencast.

## Using it with the agent

Ask in chat, for example: *plan two weeks of Instagram content for the bakery, caption each post, and schedule them*. The agent loads the `meta_studio:studio` skill and uses these tools:

| Tool | Purpose |
|---|---|
| `meta_studio_status` | Connection, accounts, publishing quota, cooldown, items awaiting approval |
| `meta_studio_posts` | `create`, `list` (calendar range), `cancel`, `run_due` |
| `meta_studio_media` | `add` (URL or local file), `list`, `delete` |
| `meta_studio_inbox` | `sync`, `list`, `draft_reply`, `pending` |
| `meta_studio_insights` | Account or per-post insights |

The tools appear only after the plugin is enabled and an account is connected.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Tools missing | Plugin not enabled, or no connection yet; run `hermes plugins list` and connect in the page |
| "Meta rate limit cooldown" | Meta throttled the app; nothing is sent until the cooldown ends. Reduce sync frequency |
| Authentication error | The user token expired or was revoked; reconnect |
| "must be reachable at a public https URL" | Register the media by URL or set `media_public_base_url` |
| A metric is shown as unavailable | Meta retired or renamed it for your `graph_version`; edit `meta_studio.insights` |
| DM reply refused | The person's last message is older than 24 hours; Meta does not allow it |

## Limitations

- Facebook native scheduling is not used; every scheduled post is published by `run_due`.
- Instagram hashtag search and competitor analysis are not implemented (they need extra Meta permissions and have tight limits); the skill researches hashtags from your own insights and public sources.
- The desktop page is English only for now.
