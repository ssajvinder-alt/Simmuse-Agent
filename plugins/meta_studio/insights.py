"""Page, Instagram account and per-post insights (read-only).

Metric names are read from ``meta_studio.insights`` in config.yaml because Meta renames and retires
metrics between Graph versions. A rejected metric is reported per metric, never fatal to the rest.
"""

from __future__ import annotations

import time
from typing import Any

from plugins.meta_studio import accounts, config, store
from plugins.meta_studio.graph import AuthError, GraphClient, GraphError, RateLimited


def _fetch(client: GraphClient, path: str, metrics: list[str], **params: Any) -> dict[str, Any]:
    """One request per metric so a single retired metric does not hide the others."""
    values: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for metric in metrics:
        try:
            rows = client.get(path, metric=metric, **params).get("data", [])
        except (AuthError, RateLimited):
            raise
        except GraphError as exc:
            errors[metric] = str(exc)
            continue
        if rows:
            row = rows[0]
            total = (row.get("total_value") or {}).get("value")
            series = row.get("values") or []
            values[metric] = total if total is not None else (series[-1].get("value") if series else None)
    return {"metrics": values, "unavailable": errors}


def account_insights(page_id: str = "", platform: str = "instagram", days: int = 7) -> dict[str, Any]:
    account = accounts.resolve_account(page_id)
    days = max(1, min(int(days), 30))
    until = int(time.time())
    window = {"since": until - days * 86400, "until": until}
    cfg = config.settings()["insights"]
    with accounts.page_client(account["page_id"]) as client:
        if platform == "instagram":
            if not account.get("ig_user_id"):
                raise ValueError("This Page has no linked Instagram professional account.")
            data = _fetch(client, f"{account['ig_user_id']}/insights", cfg["instagram_account"],
                          period="day", metric_type="total_value", **window)
        else:
            data = _fetch(client, f"{account['page_id']}/insights", cfg["facebook_page"], period="day", **window)
    return {"platform": platform, "page_id": account["page_id"], "days": days, **data}


def post_insights(post_id: int) -> dict[str, Any]:
    post = store.one("SELECT * FROM posts WHERE id = ?", [post_id])
    if post is None or post["status"] != "published" or not post["remote_id"]:
        raise ValueError(f"Post {post_id} is not published, so it has no insights yet.")
    cfg = config.settings()["insights"]
    with accounts.page_client(post["page_id"]) as client:
        if post["platform"] == "instagram":
            data = _fetch(client, f"{post['remote_id']}/insights", cfg["instagram_media"])
        else:
            data = _fetch(client, f"{post['remote_id']}/insights", cfg["facebook_page_post"])
    return {"post_id": post_id, "platform": post["platform"], **data}
