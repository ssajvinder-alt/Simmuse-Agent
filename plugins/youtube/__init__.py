"""youtube plugin: drive a YouTube channel from the agent and from the desktop Studio page.

Official YouTube Data API v3 and YouTube Analytics API over HTTPS; Google OAuth 2.0 installed-app
flow with PKCE. The desktop page talks to ``dashboard/plugin_api.py`` (``/api/plugins/youtube``);
the agent uses the four tools below. Comment replies are drafted by the agent and posted only after
a human approves them (``service.approve_reply``, not exposed as a tool).
"""

from __future__ import annotations

from pathlib import Path

from plugins.youtube import tools

_TOOLS = (
    ("youtube_read", tools.YOUTUBE_READ_SCHEMA, tools.handle_read, "📺"),
    ("youtube_manage", tools.YOUTUBE_MANAGE_SCHEMA, tools.handle_manage, "🎬"),
    ("youtube_draft_reply", tools.YOUTUBE_DRAFT_REPLY_SCHEMA, tools.handle_draft_reply, "💬"),
    ("youtube_calendar", tools.YOUTUBE_CALENDAR_SCHEMA, tools.handle_calendar, "🗓️"),
)


def register(ctx) -> None:
    for name, schema, handler, emoji in _TOOLS:
        ctx.register_tool(name=name, toolset="youtube", schema=schema, handler=handler,
                          check_fn=tools.check_youtube_requirements, emoji=emoji)
    skills_dir = Path(__file__).parent / "skills"
    for child in sorted(skills_dir.iterdir()):
        skill_md = child / "SKILL.md"
        if child.is_dir() and skill_md.exists():
            ctx.register_skill(child.name, skill_md)
