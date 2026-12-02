"""The whatsapp-marketing skill documents only actions the tool really has, and keeps its safety rails."""

from pathlib import Path

from plugins.whatsapp_marketing import tools

SKILL = Path(__file__).resolve().parents[2] / "optional-skills" / "communication" / "whatsapp-marketing" / "SKILL.md"


def test_every_tool_action_is_documented_in_the_skill():
    text = SKILL.read_text(encoding="utf-8")
    for action in tools.ACTIONS:
        assert f"`{action}`" in text, action


def test_skill_never_tells_the_agent_to_start_a_send():
    text = SKILL.read_text(encoding="utf-8").lower()
    assert "never starts a" in text and "schedule it in studio" in text
    assert "campaign_start" not in text and "campaign_schedule" not in text
