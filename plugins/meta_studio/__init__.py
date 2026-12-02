"""meta_studio plugin: Instagram Business and Facebook Pages through the official Meta Graph API.

Tools draft and schedule content, sync the comment/DM inbox, and read insights. Approving posts and
approving or sending replies are human actions served by ``dashboard/plugin_api.py`` for the desktop
Meta Studio page. Secrets (``META_APP_ID``, ``META_APP_SECRET``, ``META_USER_ACCESS_TOKEN``) live in
``.env``; behaviour lives under ``meta_studio:`` in config.yaml.
"""

from __future__ import annotations

import logging
from pathlib import Path

from plugins.meta_studio.tools import HANDLERS, TOOLS, check_requirements

logger = logging.getLogger(__name__)

_SKILL = Path(__file__).parent / "skills" / "studio" / "SKILL.md"


def register(ctx) -> None:
    for name, schema, _ in TOOLS:
        ctx.register_tool(name=name, toolset="meta_studio", schema=schema, handler=HANDLERS[name],
                          check_fn=check_requirements, requires_env=["META_APP_ID", "META_APP_SECRET"])
    ctx.register_skill("studio", _SKILL, "Plan, caption and schedule Instagram and Facebook content.")
