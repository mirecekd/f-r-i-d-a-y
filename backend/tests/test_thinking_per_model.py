# backend/tests/test_thinking_per_model.py
"""Thinking level per model: storage and fallback chain, levels_for, set_thinking with role, config builders."""

import asyncio

import pytest
from google.genai import types

from app.agent import prefs, thinking, thinking_litellm
from app.agent.catalog import catalog
from app.agent.thinking_levels import by_role, levels_for
from app.agent.voice_settings import apply_thinking

LEVEL = types.ThinkingLevel
ALL = ["minimal", "low", "medium", "high", "max"]
ENTRIES = [
    {"id": "claude-opus-5", "provider": "litellm", "roles": ["agent"], "caps": {"reasoning": True, "max_effort": "max"}},
    {"id": "gpt-x", "provider": "litellm", "roles": ["agent"], "caps": {"reasoning": True}},
    {"id": "plain", "provider": "litellm", "roles": ["agent"], "caps": {"tools": True}},
    {"id": "gemini-3.8-flash", "provider": "gemini", "roles": ["agent"]},
    {"id": "gemini-4-neon", "provider": "gemini", "roles": ["agent"]},
    {"id": "gemini-3.8-live", "provider": "gemini", "roles": ["chat"]},
    {"id": "gemini-3.8-live-extended-thinking", "provider": "gemini", "roles": ["chat"]},
]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("FRIDAY_THINKING", raising=False)
    for table in (thinking.LIVE, thinking.AGENT):
        monkeypatch.setattr(table, "no_config", set(table.no_config))
        monkeypatch.setattr(table, "bad_levels", {k: set(v) for k, v in table.bad_levels.items()})
    monkeypatch.setattr(thinking_litellm, "REJECTED", set())
    monkeypatch.setattr(thinking_litellm, "CEILING", {})
    monkeypatch.setattr(catalog, "_entries", {"all": (0.0, ENTRIES)})


def test_storage_and_fallback_chain(monkeypatch):
    assert thinking.current("a") == "high" and prefs.thinking_for("a") is None
    monkeypatch.setenv("FRIDAY_THINKING", "low")
    assert thinking.current("a") == "low"
    prefs.save_thinking("medium")
    assert thinking.current("a") == "medium" and thinking.current() == "medium"
    prefs.save_thinking_for("a", "minimal")
    assert thinking.current("a") == "minimal" and thinking.current("b") == "medium" and thinking.current() == "medium"
    assert prefs.thinking() == "medium"  # the old global key is never touched by a per-model save


def test_levels_for_each_model_family():
    assert levels_for("gemini-3.8-live", "chat") == []
    assert levels_for("gemini-3.8-live-extended-thinking", "chat") == ["low", "medium", "high"]
    assert levels_for("gemini-4-neon", "agent") == ["high"]
    assert levels_for("gemini-3.8-flash", "agent") == ["minimal", "low", "medium", "high"]
    thinking.AGENT.bad_levels["gemini-3.8-flash"] = {"minimal"}
    assert levels_for("gemini-3.8-flash", "agent") == ["low", "medium", "high"]
    assert levels_for("claude-opus-5", "agent") == ALL
    assert levels_for("gpt-x", "agent") == ["minimal", "low", "medium", "high"]
    assert levels_for("plain", "agent") == []
    assert levels_for("unknown-model", "agent") == ALL
    thinking_litellm.CEILING["claude-opus-5"] = "high"
    assert levels_for("claude-opus-5", "agent") == ["minimal", "low", "medium", "high"]
    thinking_litellm.REJECTED.add("gpt-x")
    assert levels_for("gpt-x", "agent") == []


def test_set_thinking_with_role_stores_for_that_model_only():
    assert apply_thinking("claude-opus-5", "gemini-3.8-live-extended-thinking", {"role": "agent", "level": "max"}) is None
    assert prefs.thinking_for("claude-opus-5") == "max" and prefs.thinking_for("gemini-3.8-live-extended-thinking") is None


def test_set_thinking_rejects_unoffered_and_unknown():
    chat = "gemini-3.8-live-extended-thinking"
    error = apply_thinking("claude-opus-5", chat, {"role": "chat", "level": "minimal"})
    assert error is not None and "allowed: low, medium, high" in error
    assert "not offered" in (apply_thinking("claude-opus-5", "gemini-3.8-live", {"role": "chat", "level": "low"}) or "")
    assert "unknown role" in (apply_thinking("a", "b", {"role": "other", "level": "low"}) or "")
    assert apply_thinking("claude-opus-5", chat, {"role": "agent", "level": "extreme"}) is not None
    assert prefs.thinking_for(chat) is None and prefs.thinking_for("claude-opus-5") is None


def test_old_form_without_role_sets_both_pinned_models():
    assert apply_thinking("claude-opus-5", "gemini-3.8-live", {"level": "low"}) is None
    assert prefs.thinking_for("claude-opus-5") == "low" and prefs.thinking_for("gemini-3.8-live") == "low"
    assert "unknown level" in (apply_thinking("a", "b", {"level": "extreme"}) or "")


def test_level_returns_after_switching_model_back_and_forth():
    apply_thinking("claude-opus-5", "gemini-3.8-live", {"role": "agent", "level": "max"})
    apply_thinking("gpt-x", "gemini-3.8-live", {"role": "agent", "level": "low"})
    assert by_role("gpt-x", "gemini-3.8-live")["agent"] == {"model": "gpt-x", "level": "low", "levels": ["minimal", "low", "medium", "high"]}
    assert by_role("claude-opus-5", "gemini-3.8-live")["agent"]["level"] == "max"


def test_by_role_moves_an_unoffered_stored_level_to_an_offered_one():
    prefs.save_thinking_for("gemini-3.8-flash", "max")
    assert by_role("gemini-3.8-flash", "gemini-3.8-live")["agent"]["level"] == "high"
    prefs.save_thinking_for("gemini-3.8-live-extended-thinking", "minimal")
    assert by_role("x", "gemini-3.8-live-extended-thinking")["chat"]["level"] == "low"
    assert by_role("x", "gemini-3.8-live")["chat"]["levels"] == []


def test_config_builders_use_the_level_of_their_model():
    prefs.save_thinking("high")
    prefs.save_thinking_for("gemini-3.8-flash", "low")
    prefs.save_thinking_for("gemini-3.8-live-extended-thinking", "medium")
    agent = thinking.agent_config("gemini-3.8-flash")
    live = thinking.live_config("gemini-3.8-live-extended-thinking")
    assert agent is not None and agent.thinking_level == LEVEL.LOW
    assert live is not None and live.thinking_level == LEVEL.MEDIUM
    other = thinking.agent_config("gemini-3.1-pro-preview")
    assert other is not None and other.thinking_level == LEVEL.HIGH
    prefs.save_thinking_for("claude-opus-5", "medium")
    assert thinking.litellm_effort("claude-opus-5", "max") == "medium"
    prefs.save_thinking_for("claude-opus-5", "max")
    assert thinking.litellm_effort("claude-opus-5", "max") == "max"
    assert thinking.litellm_effort("gpt-x", "max") == "high"  # no own pin: the global one


def test_models_message_has_thinking_by_role(monkeypatch):
    from app.agent_settings import SettingsMixin

    events: list[dict] = []

    class Session(SettingsMixin):
        def __init__(self):
            self.history = []

        async def emit(self, event):
            events.append(event)

    monkeypatch.setattr(catalog, "get", lambda: _entries())
    prefs.save_model("agent", "claude-opus-5")
    prefs.save_model("chat", "gemini-3.8-live-extended-thinking")
    session = Session()
    asyncio.run(session.set_thinking({"t": "set_thinking", "role": "agent", "level": "max"}))
    asyncio.run(session.set_thinking({"t": "set_thinking", "role": "chat", "level": "minimal"}))
    models = [e for e in events if e["t"] == "models"]
    assert len(models) == 1 and events[-1]["t"] == "error"
    by = models[0]["thinking_by_role"]
    assert by["agent"] == {"model": "claude-opus-5", "level": "max", "levels": ALL}
    assert by["chat"] == {"model": "gemini-3.8-live-extended-thinking", "level": "high", "levels": ["low", "medium", "high"]}
    assert models[0]["thinking_levels"] == ALL


async def _entries():
    return ENTRIES


def test_notice_about_the_next_voice_session_only_for_the_chat_role(monkeypatch):
    from app.agent_settings import SettingsMixin

    events: list[dict] = []

    class Session(SettingsMixin):
        def __init__(self):
            self.history = []

        async def emit(self, event):
            events.append(event)

    monkeypatch.setattr(catalog, "get", lambda: _entries())
    prefs.save_model("agent", "claude-opus-5")
    prefs.save_model("chat", "gemini-3.8-live-extended-thinking")
    session = Session()
    asyncio.run(session.set_thinking({"role": "agent", "level": "low"}, voice_active=True))
    assert [e["t"] for e in events] == ["models"]
    asyncio.run(session.set_thinking({"role": "chat", "level": "low"}, voice_active=True))
    assert [e["t"] for e in events] == ["models", "models", "notice"]
