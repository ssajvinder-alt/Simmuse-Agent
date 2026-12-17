"""SIMMUSE_LEAN_PAYLOAD ships the payload without its uv cache, only when asked."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from scripts.bundles import native

REPO = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("value", ["1", "true", "TRUE", " yes "])
def test_lean_payload_is_on_for_yes_values(value):
    assert native.lean_payload({"SIMMUSE_LEAN_PAYLOAD": value}) is True


@pytest.mark.parametrize("value", ["", "0", "false", "no", "later"])
def test_lean_payload_is_off_otherwise(value):
    assert native.lean_payload({"SIMMUSE_LEAN_PAYLOAD": value}) is False


def test_lean_payload_is_off_when_unset():
    assert native.lean_payload({}) is False


def test_installers_workflow_asks_for_a_lean_payload():
    workflow = REPO / ".github/workflows/saju-rai-installers.yml"
    jobs = yaml.safe_load(workflow.read_text(encoding="utf-8-sig"))["jobs"]
    assert jobs["build"]["env"]["SIMMUSE_LEAN_PAYLOAD"] == "1"
