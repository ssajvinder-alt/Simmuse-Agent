"""Read and check simmuse.yaml, and turn it into the names a build uses.

The desktop build reads one environment variable, SIMMUSE_BRAND_JSON, in
apps/desktop/product-identity.cjs. Everything here exists to produce that
value safely: every field is checked against the same patterns the .cjs
checks, so a bad file fails here with a plain message, before a long build.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SCHEMA = 1
PERMISSIONS = ("files", "terminal", "network", "browser", "microphone")
PERMISSION_VALUES = ("allow", "ask", "off")

# Kept in step with BRAND_PATTERNS in apps/desktop/product-identity.cjs.
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*( [A-Za-z0-9]+){0,3}$")
ID_RE = re.compile(r"^[a-z][a-z0-9]*(\.[a-z][a-z0-9]*){1,3}$")
COMMAND_RE = re.compile(r"^[a-z][a-z0-9]{1,23}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.IGNORECASE)

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "simmuse.yaml"


class ConfigError(ValueError):
    """simmuse.yaml is missing a value or has one the kit cannot use."""


@dataclass(frozen=True)
class Brand:
    name: str
    app_id: str
    command: str
    publisher: str
    contact: str
    updates_page: str
    permissions: dict[str, str] = field(default_factory=dict)

    @property
    def kebab(self) -> str:
        return "-".join(word.lower() for word in self.name.split())

    @property
    def pascal(self) -> str:
        return "".join(word[0].upper() + word[1:] for word in self.name.split())

    def build_env(self) -> dict[str, str]:
        """The one variable the desktop build reads."""
        value = {
            "display": self.name,
            "kebab": self.kebab,
            "pascal": self.pascal,
            "idPrefix": self.app_id,
            "cli": self.command,
        }
        return {
            "SIMMUSE_BRAND_JSON": json.dumps(
                value, separators=(",", ":"), sort_keys=True
            )
        }

    def names(self) -> dict[str, str]:
        """What each installer is called, for a person to check before building."""
        return {
            "App name": self.name,
            "App id": f"{self.app_id}.{self.kebab}",
            "Agent app name": f"{self.name} Agent",
            "Agent app id": f"{self.app_id}.{self.kebab}-bundled",
            "Installer files": f"{self.pascal}Bundled-<version>-<system>-<chip>",
            "Terminal command": self.command,
            "Publisher": self.publisher,
        }


def _text(section: dict[str, Any], key: str, where: str) -> str:
    value = section.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where}.{key} is missing; give it a value in simmuse.yaml")
    return value.strip()


def _section(document: dict[str, Any], key: str) -> dict[str, Any]:
    value = document.get(key)
    if not isinstance(value, dict):
        raise ConfigError(f"the '{key}:' section is missing from simmuse.yaml")
    return value


def parse(document: Any) -> Brand:
    if not isinstance(document, dict):
        raise ConfigError("simmuse.yaml must be a set of 'key: value' lines")
    if document.get("schema") != SCHEMA:
        raise ConfigError(f"schema must be {SCHEMA}")

    app = _section(document, "app")
    name = _text(app, "name", "app")
    if not NAME_RE.match(name):
        raise ConfigError(
            "app.name must be 1 to 4 words of letters and digits, starting with a letter"
        )
    app_id = _text(app, "id", "app")
    if not ID_RE.match(app_id):
        raise ConfigError(
            "app.id must look like com.yourname (lowercase, dots between parts)"
        )
    command = _text(app, "command", "app")
    if not COMMAND_RE.match(command):
        raise ConfigError(
            "app.command must be 2 to 24 lowercase letters or digits, starting with a letter"
        )

    publisher = _section(document, "publisher")
    publisher_name = _text(publisher, "name", "publisher")
    contact = _text(publisher, "contact", "publisher")
    if not EMAIL_RE.match(contact):
        raise ConfigError("publisher.contact must be an email address")

    updates = _section(document, "updates")
    page = _text(updates, "page", "updates")
    if not page.startswith("https://"):
        raise ConfigError("updates.page must start with https://")

    raw_permissions = document.get("permissions") or {}
    if not isinstance(raw_permissions, dict):
        raise ConfigError("permissions must be a list of 'name: allow|ask|off' lines")
    permissions: dict[str, str] = {}
    for key, value in raw_permissions.items():
        if key not in PERMISSIONS:
            raise ConfigError(
                f"unknown permission '{key}'; use one of: {', '.join(PERMISSIONS)}"
            )
        # YAML reads a bare `off` as False; accept it as meaning off.
        value = "off" if value is False else value
        if value not in PERMISSION_VALUES:
            raise ConfigError(f"permissions.{key} must be allow, ask or off")
        permissions[key] = value
    for key in PERMISSIONS:
        permissions.setdefault(key, "ask")

    return Brand(name, app_id, command, publisher_name, contact, page, permissions)


def load(path: Path | str = DEFAULT_PATH) -> Brand:
    import yaml  # PyYAML ships on every GitHub runner and in the dev tools.

    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ConfigError(f"no simmuse.yaml at {path}") from None
    try:
        document = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ConfigError(f"simmuse.yaml is not valid YAML: {error}") from None
    return parse(document)
