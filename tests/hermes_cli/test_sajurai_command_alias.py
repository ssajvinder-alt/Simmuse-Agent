"""``sajurai`` is the product command; ``hermes`` stays a working compatibility alias.

Every identity matcher that recognises the CLI by its executable name (gateway process
identity, the approval guard, the cron lifecycle guard) must treat both spellings alike, or a
``sajurai gateway stop`` slips past the guards that stop an agent killing its own gateway.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from cron.lifecycle_guard import contains_gateway_lifecycle_command
from gateway.status import looks_like_gateway_command_line
from hermes_cli import _launchers
from tools.approval_detection import detect_dangerous_command

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("exe", ["sajurai", "hermes"])
def test_both_spellings_are_the_gateway(exe: str) -> None:
    assert looks_like_gateway_command_line(f"/home/u/.local/bin/{exe} gateway run")
    assert looks_like_gateway_command_line(f"/home/u/.local/bin/{exe} -p ops gateway run")


@pytest.mark.parametrize("exe", ["sajurai", "hermes"])
def test_both_spellings_hit_the_dangerous_command_guards(exe: str) -> None:
    flagged, _key, description = detect_dangerous_command(f"{exe} gateway restart")
    assert flagged and "gateway" in description
    assert detect_dangerous_command(f"{exe} update")[0]


@pytest.mark.parametrize("exe", ["sajurai", "hermes"])
def test_both_spellings_hit_the_cron_lifecycle_guard(exe: str) -> None:
    assert contains_gateway_lifecycle_command(f"{exe} gateway stop")


def test_console_script_and_launcher_alias_ship_together() -> None:
    scripts = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
    assert scripts["sajurai"] == scripts["hermes"] == "hermes_cli.main:main"
    assert _launchers.ENTRY_POINTS["sajurai"] == _launchers.ENTRY_POINTS["hermes"]
    assert {"sajurai", "hermes"} <= set(_launchers.WINDOWS_BIN_LAUNCHERS)
