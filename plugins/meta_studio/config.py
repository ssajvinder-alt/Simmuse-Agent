"""Settings and credentials for Meta Studio.

Behaviour lives in ``config.yaml`` under ``meta_studio:``; secrets live in ``.env`` only and are read
through ``agent.secret_scope.get_secret`` so one process serving several profiles never answers with
the launch profile's credentials. State is resolved per call (``get_hermes_home()``), never cached.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from agent.secret_scope import get_secret
from hermes_constants import get_hermes_home

APP_ID_ENV = "META_APP_ID"
APP_SECRET_ENV = "META_APP_SECRET"
USER_TOKEN_ENV = "META_USER_ACCESS_TOKEN"

# Least privilege for the features in this plugin; each maps to an App Review submission item.
DEFAULT_SCOPES = [
    "pages_show_list", "pages_read_engagement", "pages_manage_posts", "pages_manage_engagement",
    "pages_messaging", "read_insights", "business_management",
    "instagram_basic", "instagram_content_publish", "instagram_manage_comments",
    "instagram_manage_messages", "instagram_manage_insights",
]

DEFAULTS: dict[str, Any] = {
    "graph_version": "v23.0",
    "scopes": DEFAULT_SCOPES,
    "oauth_redirect_uri": "",
    # "required": agent-created posts wait for a human approval before they can publish.
    "post_approval": "required",
    # Local safety caps, deliberately below Meta's (Instagram allows 100 API-published posts per 24h).
    "max_publishes_per_day": 25,
    "max_replies_per_hour": 20,
    # Meta only allows replying to a DM within 24h of the user's last message.
    "dm_window_hours": 24,
    # Instagram fetches media itself, so it must be a public https URL; local files are served from here.
    "media_public_base_url": "",
    # Metric names change between Graph versions; keep them in config so a deprecation is a config edit.
    "insights": {
        "facebook_page": ["page_post_engagements", "page_media_view", "page_follows"],
        "facebook_page_post": ["post_reactions_like_total", "post_clicks"],
        "instagram_account": ["reach", "views", "accounts_engaged", "total_interactions"],
        "instagram_media": ["reach", "likes", "comments", "shares", "saved", "total_interactions"],
    },
}


def studio_dir() -> Path:
    path = get_hermes_home() / "meta_studio"
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings() -> dict[str, Any]:
    from hermes_cli.config import cfg_get, load_config_readonly
    configured = cfg_get(load_config_readonly(), "meta_studio", default={})
    merged = dict(DEFAULTS)
    if isinstance(configured, dict):
        for key, value in configured.items():
            if key == "insights" and isinstance(value, dict):
                merged[key] = {**DEFAULTS["insights"], **value}
            elif key in DEFAULTS:
                merged[key] = value
    return merged


def app_credentials() -> tuple[str, str]:
    return get_secret(APP_ID_ENV) or "", get_secret(APP_SECRET_ENV) or ""


def user_token() -> str:
    return get_secret(USER_TOKEN_ENV) or ""


def is_configured() -> bool:
    """Reachability for the tool gate: an app is registered and a user has connected."""
    return all(app_credentials()) and bool(user_token())
