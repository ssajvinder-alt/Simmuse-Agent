# YouTube Studio

Saju Rai can run a YouTube channel: read the channel overview and analytics, list, upload and schedule videos, edit titles, descriptions, tags and thumbnails, manage playlists, and read and answer comments. The agent drives it with four tools, and the desktop app has a **YouTube Studio** page (⌘K → "YouTube Studio", route `/studio/youtube`) for the same data.

It uses the official **YouTube Data API v3** and **YouTube Analytics API v2** over HTTPS, signed in with Google OAuth 2.0 (installed-app flow, authorization code + PKCE). Nothing is sent anywhere except `accounts.google.com`, `oauth2.googleapis.com`, `www.googleapis.com` and `youtubeanalytics.googleapis.com`.

:::warning Comments are never posted without you
The agent can only **draft** a reply (`youtube_draft_reply`). Drafts wait in the **Approval queue** on the Comments tab. A reply is posted to YouTube only when you press **Approve and post**, and only with the exact text you saw: if the draft changed after you opened it, the approval is refused. No agent tool can approve or post a reply.
:::

## Setup

You bring your own Google OAuth client (Google does not allow a shared one for sensitive scopes without a review).

1. In [Google Cloud Console](https://console.cloud.google.com/), create or pick a project and enable **YouTube Data API v3** and **YouTube Analytics API**.
2. Configure the OAuth consent screen (External, add yourself as a test user while the app is in testing).
3. Create an **OAuth client ID** of type **Desktop app**. Copy the client id and client secret.
4. Enable the plugin and start a new session so the tools load:

   ```bash
   hermes plugins enable youtube
   ```

5. Open the **YouTube Studio** page, paste the client id and secret, press **Save credentials**, then **Sign in with Google**. Your browser opens the consent page; Google redirects to a one-shot listener on `127.0.0.1` and Saju Rai finishes the sign-in. The page needs the backend and your browser on the same machine.

Scopes requested: `youtube.force-ssl` (manage videos, playlists, comments), `youtube.upload`, `yt-analytics.readonly`.

### Where credentials live

| Item | Location |
|---|---|
| OAuth client id (public) | `config.yaml` → `youtube.client_id` |
| OAuth client secret | `.env` → `YOUTUBE_CLIENT_SECRET` |
| Refresh token | `.env` → `YOUTUBE_REFRESH_TOKEN` |
| Access token | memory only, refreshed on demand |

Both are read through the profile secret scope, so each profile has its own channel connection. **Disconnect** on the page revokes the grant at Google and removes the refresh token. Reply drafts, the content calendar and upload jobs are stored in `plugin-data/youtube/data.db` under the profile's home; they hold no credentials.

## What the agent can do

| Tool | Actions |
|---|---|
| `youtube_read` | `status`, `channel`, `analytics`, `videos`, `video`, `playlists`, `playlist_items`, `comments`, `replies`, `uploads` |
| `youtube_manage` | `update_video` (title, description, tags, category, visibility, `publish_at`), `set_thumbnail`, `upload_video`, `upload_status`, `resume_upload`, playlist create/update/delete/add/remove |
| `youtube_draft_reply` | Queue a comment reply for your approval |
| `youtube_calendar` | `list`, `add`, `update`, `delete` on the local content calendar |

The tools appear once an OAuth client is saved. Ask in plain language: "How did last month go?", "Retitle my latest video and schedule it for Friday 3pm", "Draft replies to the new comments".

The bundled **`youtube:youtube-studio`** skill (`skill_view("youtube:youtube-studio")`) teaches the agent to draft titles, descriptions, tags and thumbnail text from your analytics, and to plan a content calendar.

### Uploads and scheduling

- `upload_video` takes a path to a video file on the machine running the backend (mp4, mov, mkv, webm, avi, m4v, mpeg, wmv, flv, 3gp; other file types are refused). It runs in the background as a **resumable upload** in 8 MiB chunks. After a network error or a 5xx it asks YouTube how much it received and continues from there; a failed job can be resumed with `resume_upload` or the **Resume** button.
- New uploads are **private** unless you say otherwise.
- `publish_at` (RFC 3339, for example `2026-12-24T15:00:00Z`) schedules the video: it stays private until then. Clear it with an empty `publish_at`.
- Thumbnails: jpg, png or gif up to 2 MB. Your channel must be verified to set custom thumbnails.

## Desktop page

| Tab | |
|---|---|
| Overview | subscribers, views, video count; watch time, subscribers gained and lost, likes and comments for the last 7, 28 or 90 days; top videos |
| Videos | uploads with views, duration, visibility and schedule; edit dialog (title, description, tags, visibility, schedule, thumbnail); upload dialog with progress |
| Playlists | create, delete, add and remove videos |
| Comments | the approval queue (edit, approve, reject) and recent comment threads with a draft-reply box |
| Calendar | the content calendar (idea, scripted, scheduled, published, skipped) |

## Quota

The Data API allows 10,000 units per day by default. Reads cost 1 unit, writes 50, an upload 1,600 (about six uploads a day), a thumbnail 50. Listing videos reads the uploads playlist, not `search` (100 units). A `quotaExceeded` response is shown as an error; it resets at midnight Pacific time. Unverified API projects can only upload private videos until Google audits them.

## REST API

The page uses the plugin's router under `/api/plugins/youtube/`: `status`, `setup`, `auth/start|status|disconnect`, `channel`, `analytics`, `videos`, `uploads`, `playlists`, `comments`, `replies` (with `approve` and `reject`), `calendar`. Sign-in failures are HTTP 424 with `detail.code == "youtube_auth"`, never 401 or 403, because the desktop treats those from the gateway as "reconnect".

## Troubleshooting

| Symptom | Fix |
|---|---|
| "Google rejected the saved sign-in" | The token was revoked or expired (test-mode projects expire refresh tokens after 7 days). Sign in again. |
| "Google returned no refresh token" | Remove the app at [myaccount.google.com/permissions](https://myaccount.google.com/permissions) and sign in again. |
| `access_denied` on sign-in | Add your Google account as a test user on the consent screen. |
| Agent has no YouTube tools | `hermes plugins enable youtube`, save the OAuth client, then start a new session. |
| Analytics empty | Analytics lags about two days; very small channels return sparse data. |
