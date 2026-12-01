# backend/tests/test_open_page.py
import asyncio

import pytest

from app.tools_friday import Ctx
from app.voice.tools import ToolRegistry
from app.webpages.open import allowed_hosts, open_sites, register_open_tool, url_host

DASHBOARD = "https://www.worldmonitor.app/dashboard"


def call(args, sent):
    async def emit(msg):
        sent.append(msg)

    registry = ToolRegistry()
    register_open_tool(registry, Ctx(None, emit))  # pyright: ignore[reportArgumentType]
    return asyncio.run(registry.tools["open_page"].handler(args))


def test_builtin_key_emits_message():
    sent = []
    out = call({"site": "worldmonitor"}, sent)
    assert out["ok"] is True and out["opened"] == "worldmonitor" and "pop-ups" in out["note"]
    assert sent == [{"t": "open_page", "url": DASHBOARD, "title": "worldmonitor", "hosts": ["www.worldmonitor.app"]}]


def test_builtin_url_with_title():
    sent = []
    assert call({"url": DASHBOARD, "title": "  World   dashboard "}, sent)["ok"] is True
    assert sent[0]["title"] == "World dashboard"


def test_env_site_allowed(monkeypatch):
    monkeypatch.setenv("FRIDAY_OPEN_SITES", "Quakes=https://quakes.example.org/live, bad=http://x.example, =https://y.example")
    assert open_sites()["quakes"] == "https://quakes.example.org/live"
    assert "bad" not in open_sites() and len(open_sites()) == 2
    sent = []
    assert call({"site": "quakes"}, sent)["ok"] is True
    assert sent[0]["url"] == "https://quakes.example.org/live"
    assert set(sent[0]["hosts"]) == {"www.worldmonitor.app", "quakes.example.org"}
    assert call({"url": "https://quakes.example.org/other"}, [])["ok"] is True


@pytest.mark.parametrize("args", [
    {"url": "http://www.worldmonitor.app/dashboard"},
    {"url": "https://evil.example/dashboard"},
    {"url": "https://user:pw@www.worldmonitor.app/dashboard"},
    {"url": "https://www.worldmonitor.app@evil.example/"},
    {"url": "https://www.worldmonitor.app.evil.example/"},
    {"url": DASHBOARD + "?" + "a" * 300},
    {"site": "unknown"},
    {},
    {"url": 5},
])
def test_refused(args):
    sent = []
    out = call(args, sent)
    assert "error" in out and "only open listed sites" in out["error"] and "worldmonitor" in out["error"]
    assert sent == []


def test_url_host():
    assert url_host(DASHBOARD) == "www.worldmonitor.app"
    assert url_host("https://a.example:99999/") is None
    assert allowed_hosts() == ["www.worldmonitor.app"]
