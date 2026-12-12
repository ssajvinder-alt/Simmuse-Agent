# Saju Rai: Launch & Promotion Plan

Status check (2026-12-12): public repo, 0 stars, newest downloadable release v0.1.2 (pre-release, files still named `SimmuseBundled-0.0.0-*`), v0.2.0 / v0.2.1 are unpublished drafts, 10 installer downloads total, no Windows build, Vercel Web Analytics not enabled on `si-business`.

Goal for 30 days: 100 GitHub stars, 300 installer downloads, 20 people in a feedback channel.

## Phase 0: Fix before you announce (do first, ~1 day)
- [ ] Publish v0.2.1 as a real release (not draft). Rename assets to `SajuRai-<version>-*`, fix the 0.0.0 version string.
- [ ] Add a Windows installer, or say clearly "Linux and macOS today, Windows soon".
- [ ] Repo settings: homepage -> your own site (currently Nous Research's), topics: `ai-agent`, `llm`, `telegram-bot`, `self-hosted`, `cli`, `mcp`, `agent-skills`.
- [ ] README: add a 30-60 s demo GIF or video and one screenshot above the fold. Keep the "Based on Hermes Agent by Nous Research" credit.
- [ ] `si-business` site: one Download button to the latest release. Enable Web Analytics (Vercel dashboard -> Analytics -> Enable) and add `track('download')`. Needs the source repo.
- [ ] Turn on GitHub Discussions for feedback.

## Phase 1: Launch week
| Day | Action |
|---|---|
| Tue | Show HN (post below), weekday morning US time. Stay online 3-4 h to answer every comment. |
| Tue | X/LinkedIn thread with the demo video. |
| Wed | Reddit: r/selfhosted, r/LocalLLaMA (one subreddit per day, tailor the text, read each one's self-promo rules first). |
| Thu | Nous Research Discord: share as a downstream project, credit them. |
| Fri | Product Hunt (needs a hunter or your own account, gallery images, tagline). |

## Phase 2: Weeks 2-4
- One tutorial per week: "Run an AI agent on a $5 VPS", "Daily report on Telegram with the cron scheduler", "Teach it a skill once, reuse forever".
- Submit to awesome-ai-agents style lists and MCP/skills catalogs (open PRs, follow each list's rules).
- Ship a small release every 1-2 weeks; each one is a reason to post again.
- Reply to every issue within 24 h. Ask early users for a one-line testimonial.

## Metrics to watch
GitHub stars, release asset download counts (`gh api repos/ssajvinder-alt/Simmuse-Agent/releases`), site visits and `download` events once analytics is on, Discussions activity.

---

## Draft copy (edit before posting; replace anything you can't back up)

### Show HN
**Title:** Show HN: Saju Rai, a self-hosted AI agent that learns skills across sessions

**Body:**
I've been building Saju Rai, a personal AI agent based on Hermes Agent by Nous Research. One agent core runs in a CLI, a terminal UI, a desktop app, and a messaging gateway (Telegram, Discord, Slack and others).

What it does:
- Creates skills from experience and improves them while you use it
- Keeps memory and searches past conversations
- Runs scheduled jobs in plain language (daily reports, backups)
- Delegates to subagents; works with any model provider (OpenRouter, OpenAI, your own endpoint)
- Runs on a laptop, a $5 VPS, or serverless backends

Download (Linux/macOS): https://github.com/ssajvinder-alt/Simmuse-Agent/releases
Docs: https://ssajvinder-alt.github.io/Simmuse-Agent/docs/

It's early, and I'd like to hear what breaks. Credit to the Hermes Agent team for the foundation.

### Reddit (r/selfhosted)
**Title:** I built a self-hosted AI agent you can talk to from Telegram while it works on your server

Short pitch (3 lines), a GIF, install one-liner from the README, link to releases, "based on Hermes Agent by Nous Research", ask for feedback. Don't paste the same text into other subreddits.

### X / LinkedIn thread
1. Meet Saju Rai: an AI agent that gets better the more you use it. Self-hosted, any model. [demo video]
2. Talk to it from the terminal, desktop app, or Telegram/Discord/Slack: same agent, same memory.
3. It writes its own skills after hard tasks and reuses them.
4. Schedule jobs in plain English: "every morning, summarize my repos."
5. Runs on a $5 VPS. Built on Hermes Agent by @NousResearch.
6. Download + docs: [links]. Feedback welcome.

### Product Hunt
**Tagline:** The self-hosted AI agent that learns from you.
**Description:** One agent across CLI, desktop and chat apps, with memory, self-made skills, scheduled jobs and subagents. Use any model.

### Discord (Nous Research)
"Hi all, I've built a downstream project on Hermes Agent called Saju Rai (desktop builds + packaging). Link: ... Would love feedback from this community, and happy to contribute fixes upstream."

---

## What Claude can and can't do here
- Can: write/edit this copy, README changes, release notes, the site code once the `si-business` repo is attached, and pull download stats from GitHub and Vercel.
- Can't: post to HN, Reddit, X, Product Hunt or Discord; publish releases without your go-ahead; enable Vercel Analytics (dashboard step).
