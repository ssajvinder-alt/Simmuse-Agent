"""SIMMUSE_LEAN_PAYLOAD ships a smaller payload (no uv cache, no on-demand GPU
engines), only when asked."""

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


TOOLS = [
    "git",
    "llamacpp-cpu",
    "llamacpp-cuda",
    "llamacpp-hip",
    "llamacpp-vulkan",
    "python",
]


def test_lean_build_leaves_out_the_gpu_engines_users_download_on_demand():
    kept = native.lean_tool_names(TOOLS, {"SIMMUSE_LEAN_PAYLOAD": "1"})
    assert kept == ["git", "llamacpp-cpu", "llamacpp-vulkan", "python"]


def test_full_build_keeps_every_tool():
    assert native.lean_tool_names(TOOLS, {}) == TOOLS


def test_on_demand_tools_are_real_llamacpp_backends():
    from hermes_cli.local_runtime.binaries import BACKEND_PACKAGES

    assert set(native.LEAN_ON_DEMAND_TOOLS) <= set(BACKEND_PACKAGES.values())
    # The engines that still ship let local models run offline on any machine.
    assert {"llamacpp-cpu", "llamacpp-vulkan"}.isdisjoint(native.LEAN_ON_DEMAND_TOOLS)
