# backend/tests/test_imaging_wiring.py
"""The imaging tools are registered on a session with the documented flags and warnings in their descriptions."""

from app import agent_wiring
from app.scene import SceneStore


def session_tools():
    async def emit(msg):
        return None

    from app.voice.tools import ToolRegistry

    return agent_wiring.AgentSession(SceneStore(), emit, ToolRegistry()).registry.tools


def test_session_registers_imaging_tools(monkeypatch):
    monkeypatch.setenv("FRIDAY_HOUSE_TOOLS", "1")
    tools = session_tools()
    for name in ("image_edit", "image_generate", "house_from_sources", "house_refine"):
        assert tools[name].long and tools[name].scheduling == "WHEN_IDLE"
    assert not tools["image_compare"].long
    for name in ("image_edit", "image_compare"):
        assert "originals are always kept" in tools[name].description.lower()
    assert "AI-generated" in tools["image_edit"].description and "faces" in tools["image_edit"].description


HOUSE_TOOLS = ("house_from_sources", "house_refine", "building_from_spec", "building_furnish", "building_scale_to_room")


def test_house_tools_are_off_by_default(monkeypatch):
    monkeypatch.delenv("FRIDAY_HOUSE_TOOLS", raising=False)
    tools = session_tools()
    assert not set(HOUSE_TOOLS) & set(tools) and "plan_check" not in tools
    assert {"image_edit", "image_generate", "pack_generate"} <= set(tools)
    pack_tool = tools["pack_generate"]
    assert "building" not in pack_tool.parameters["properties"]["pack"]["enum"] and "building" not in pack_tool.description


def test_house_tools_switch_brings_them_back(monkeypatch):
    monkeypatch.setenv("FRIDAY_HOUSE_TOOLS", "1")
    tools = session_tools()
    assert {"house_from_sources", "house_refine", "building_furnish", "plan_check"} <= set(tools)
    assert "building" in tools["pack_generate"].parameters["properties"]["pack"]["enum"]


def test_prompts_mention_the_building_only_with_the_switch(monkeypatch):
    from app.agent.prompt import agent_prompt, chat_prompt
    from app.voice.prompt import build_prompt

    monkeypatch.delenv("FRIDAY_HOUSE_TOOLS", raising=False)
    for text in (agent_prompt(), chat_prompt("en-US"), build_prompt("en-US", "English")):
        assert "building" not in text and "image_generate" in text
    monkeypatch.setenv("FRIDAY_HOUSE_TOOLS", "1")
    assert "building_furnish" in agent_prompt() and "building" in chat_prompt("en-US") and "building" in build_prompt("en-US", "English")
