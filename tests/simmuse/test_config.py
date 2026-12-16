"""simmuse.yaml checks, and the brand handed to the desktop build."""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.simmuse.config import DEFAULT_PATH, ConfigError, load, parse

ROOT = Path(__file__).resolve().parents[2]

GOOD = {
    "schema": 1,
    "app": {"name": "Daftar Sahayak", "id": "in.example", "command": "daftar"},
    "publisher": {"name": "Example Office", "contact": "team@example.in"},
    "updates": {"page": "https://example.in/releases"},
    "permissions": {"files": "ask", "microphone": False},
}


def with_change(path: str, value):
    document = copy.deepcopy(GOOD)
    *parents, last = path.split(".")
    target = document
    for key in parents:
        target = target[key]
    if value is None:
        del target[last]
    else:
        target[last] = value
    return document


def test_repository_file_reproduces_todays_names():
    brand = load(DEFAULT_PATH)
    assert json.loads(brand.build_env()["SIMMUSE_BRAND_JSON"]) == {
        "display": "Saju Rai",
        "kebab": "saju-rai",
        "pascal": "SajuRai",
        "idPrefix": "com.sajurai",
        "cli": "sajurai",
    }


def test_new_brand_names():
    brand = parse(GOOD)
    assert brand.kebab == "daftar-sahayak"
    assert brand.pascal == "DaftarSahayak"
    assert brand.names()["Agent app id"] == "in.example.daftar-sahayak-bundled"
    # Unlisted permissions default to ask; YAML's bare `off` is read as False.
    assert brand.permissions == {
        "files": "ask",
        "terminal": "ask",
        "network": "ask",
        "browser": "ask",
        "microphone": "off",
    }


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        ("schema", 2, "schema"),
        ("app.name", "Saju; Rai", "app.name"),
        ("app.name", None, "app.name is missing"),
        ("app.id", "SajuRai", "app.id"),
        ("app.command", "saju rai", "app.command"),
        ("publisher.contact", "not-an-email", "publisher.contact"),
        ("updates.page", "http://example.in", "https://"),
        ("permissions.camera", "allow", "unknown permission"),
        ("permissions.files", "maybe", "permissions.files"),
    ],
)
def test_bad_values_fail_with_a_plain_message(path, value, message):
    with pytest.raises(ConfigError, match=message.replace(".", r"\.")):
        parse(with_change(path, value))


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError, match="no simmuse.yaml"):
        load(tmp_path / "simmuse.yaml")


def test_cli_env_line():
    result = subprocess.run(
        [sys.executable, "-m", "scripts.simmuse", "env"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    key, _, value = result.stdout.strip().partition("=")
    assert key == "SIMMUSE_BRAND_JSON"
    assert json.loads(value)["display"] == "Saju Rai"


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_desktop_build_reads_the_brand():
    """The .cjs accepts what the Python side emits, and rejects a hand-edited bad value."""
    script = (
        "console.log(JSON.stringify(require('./apps/desktop/product-identity.cjs')))"
    )
    env_line = parse(GOOD).build_env()
    base = {
        k: v for k, v in os.environ.items() if not k.startswith(("HERMES_", "SIMMUSE_"))
    }
    out = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={**base, **env_line, "HERMES_DESKTOP_VARIANT": "bundled"},
        check=True,
    )
    identity = json.loads(out.stdout)
    assert identity["displayName"] == "Daftar Sahayak Agent"
    assert identity["appId"] == "in.example.daftar-sahayak-bundled"
    assert identity["cliName"] == "daftar"

    bad = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env={**base, "SIMMUSE_BRAND_JSON": '{"display":"x;rm -rf"}'},
        check=False,
    )
    assert bad.returncode != 0
    assert "SIMMUSE_BRAND_JSON.display" in bad.stderr
