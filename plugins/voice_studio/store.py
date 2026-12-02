"""Definition storage: one JSON file per agent under ``<HERMES_HOME>/voice_studio/agents/``."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from hermes_constants import get_hermes_home

from plugins.voice_studio.definition import DefinitionError, normalize, valid_id


def agents_dir() -> Path:
    return get_hermes_home() / "voice_studio" / "agents"


def _path(agent_id: str) -> Path:
    if not valid_id(agent_id):
        raise DefinitionError("invalid agent id")
    return agents_dir() / f"{agent_id}.json"


def list_agents() -> list[dict[str, Any]]:
    out = []
    for path in sorted(agents_dir().glob("*.json")):
        try:
            out.append(json.loads(path.read_text(encoding="utf-8-sig")))
        except (OSError, ValueError):
            continue  # a hand-edited broken file must not hide the other agents
    return sorted(out, key=lambda d: d.get("updated_at", 0), reverse=True)


def get_agent(agent_id: str) -> dict[str, Any] | None:
    try:
        return json.loads(_path(agent_id).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None


def save_agent(definition: dict[str, Any]) -> dict[str, Any]:
    """Validate and write atomically; keeps ``created_at`` of an existing agent."""
    clean = normalize(definition, agent_id=definition.get("id"))
    existing = get_agent(clean["id"])
    if existing and isinstance(existing.get("created_at"), (int, float)):
        clean["created_at"] = existing["created_at"]
    path = _path(clean["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(clean, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return clean


def delete_agent(agent_id: str) -> bool:
    try:
        _path(agent_id).unlink()
        return True
    except FileNotFoundError:
        return False
