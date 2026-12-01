# backend/tests/test_plan_model.py
"""plan_model: default pick from the catalog, env and pref override, flash fallback, non-vision pins are ignored."""

import asyncio

import pytest

from app.agent import prefs
from app.agent.catalog import catalog
from app.imaging import house, plan_model


def run(coro):
    return asyncio.run(coro)


def entry(mid, provider="gemini", vision=True):
    return {"id": mid, "provider": provider, "label": mid, "group": "g", "roles": ["agent"], "caps": {"vision": vision}}


@pytest.fixture
def fake_catalog(monkeypatch):
    monkeypatch.delenv("FRIDAY_PLAN_MODEL", raising=False)

    def install(entries):
        async def get():
            return entries

        monkeypatch.setattr(catalog, "get", get)
        monkeypatch.setattr(catalog, "entries_for", lambda p: [e for e in entries if e["provider"] == p])
        monkeypatch.setattr(catalog, "provider_of", lambda m: next((e["provider"] for e in entries if e["id"] == m), None))

        async def vision(m):
            return next((bool(e["caps"]["vision"]) for e in entries if e["id"] == m), False)

        monkeypatch.setattr(plan_model, "is_vision_capable", vision)

    return install


GEMINI = [entry("gemini-3-flash-preview"), entry("gemini-3.1-pro-preview"), entry("gemini-3-pro-preview"),
          entry("gemini-2.5-pro"), entry("gemini-3.1-flash"), entry("claude", "litellm"), entry("blind", "litellm", False)]


def test_default_is_the_strongest_pro_not_older_than_3(fake_catalog):
    fake_catalog(GEMINI)
    assert run(plan_model.pick_plan_model("claude")) == "gemini-3.1-pro-preview"


def test_a_stable_pro_beats_its_preview_and_pro_beats_a_newer_flash(fake_catalog):
    fake_catalog([entry("gemini-3-pro-preview"), entry("gemini-3-pro"), entry("gemini-4-flash")])
    assert run(plan_model.pick_plan_model("x")) == "gemini-3-pro"


def test_only_flash_is_used_when_no_pro_exists(fake_catalog):
    fake_catalog([entry("gemini-3-flash-preview"), entry("gemini-3.1-flash"), entry("gemini-2.5-pro")])
    assert run(plan_model.pick_plan_model("x")) == "gemini-3.1-flash"


def test_empty_catalog_falls_back_to_flash_latest(fake_catalog):
    fake_catalog([])
    assert run(plan_model.pick_plan_model("x")) == "gemini-flash-latest"
    assert run(house.pick_model("x")) == "gemini-flash-latest"


def test_env_override_wins(fake_catalog, monkeypatch):
    fake_catalog(GEMINI)
    monkeypatch.setenv("FRIDAY_PLAN_MODEL", "gemini-3-flash-preview")
    assert run(plan_model.pick_plan_model("claude")) == "gemini-3-flash-preview"


def test_pref_is_used_when_the_env_is_empty(fake_catalog):
    fake_catalog(GEMINI)
    prefs.save_model("agent", "claude")
    current = prefs._read()
    current["plan_model"] = "gemini-3-pro-preview"
    prefs._write(current)
    assert run(plan_model.pick_plan_model("claude")) == "gemini-3-pro-preview"


def test_a_non_vision_or_unknown_override_is_ignored(fake_catalog, monkeypatch):
    fake_catalog(GEMINI)
    for bad in ("blind", "no-such-model"):
        monkeypatch.setenv("FRIDAY_PLAN_MODEL", bad)
        assert run(plan_model.pick_plan_model("claude")) == "gemini-3.1-pro-preview"


def test_the_pinned_agent_model_is_ignored_unless_asked_for(fake_catalog, monkeypatch):
    fake_catalog(GEMINI)
    assert run(plan_model.pick_plan_model("claude")) == "gemini-3.1-pro-preview"
    monkeypatch.setenv("FRIDAY_PLAN_MODEL", "agent")
    assert run(plan_model.pick_plan_model("claude")) == "claude"
    assert run(plan_model.pick_plan_model("claude", pdf=True)) == "gemini-3.1-pro-preview"
    assert run(plan_model.pick_plan_model("blind")) == "gemini-3.1-pro-preview"


def test_a_litellm_override_is_refused_for_pdfs(fake_catalog, monkeypatch):
    fake_catalog(GEMINI)
    monkeypatch.setenv("FRIDAY_PLAN_MODEL", "claude")
    assert run(plan_model.pick_plan_model("x")) == "claude"
    assert run(plan_model.pick_plan_model("x", pdf=True)) == "gemini-3.1-pro-preview"
