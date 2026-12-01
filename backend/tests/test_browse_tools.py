# backend/tests/test_browse_tools.py
"""browse_task tool: registration, approval flag, frames and messages, locking, readable errors (fake page, fake model)."""

import asyncio
import contextlib
import io

from browse_fakes import FakePage, ScriptedModel, call, reply, sync
from PIL import Image

from app.browse import runner, tools
from app.browse.guard import enabled
from app.tools_friday.ctx import Ctx
from app.voice.tools import ToolRegistry


class FakeCtx(Ctx):
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def emit(self, msg: dict) -> None:  # type: ignore[override]
        self.sent.append(msg)


def jpeg(size: int = 64, noisy: bool = False) -> bytes:
    img = Image.effect_noise((size, size), 100).convert("RGB") if noisy else Image.new("RGB", (size, size), "white")
    out = io.BytesIO()
    img.save(out, "JPEG", quality=95)
    return out.getvalue()


def setup(monkeypatch, model: ScriptedModel, page: FakePage | None = None):
    page = page or FakePage()

    @contextlib.asynccontextmanager
    async def fake_open(nav):
        yield page

    async def public(host, port):
        return ["93.184.216.34"]

    monkeypatch.setattr(runner, "open_page", fake_open)
    monkeypatch.setattr(tools, "make_decide", lambda: model)
    monkeypatch.setattr(tools.guard.NavigationGuard, "__init__", _init_with_public(public), raising=True)
    ctx = FakeCtx()
    registry = ToolRegistry()
    tools.register_browse_tools(registry, ctx)
    return registry.tools["browse_task"], ctx, page


def _init_with_public(resolver):
    original = tools.guard.NavigationGuard.__init__

    def init(self, run_hosts, patterns=None, _resolver=None):
        original(self, run_hosts, patterns, resolver)

    return init


def test_enabled_switch(monkeypatch):
    monkeypatch.delenv("FRIDAY_BROWSE", raising=False)
    assert not enabled()
    monkeypatch.setenv("FRIDAY_BROWSE", "1")
    assert enabled()


def test_tool_is_risky_long_when_idle(monkeypatch):
    tool, _, _ = setup(monkeypatch, ScriptedModel([]))
    assert tool.risky and tool.long and tool.scheduling == "WHEN_IDLE"
    assert tool.confirm_summary
    text = tool.confirm_summary({"goal": "find the heading", "start_url": "https://Example.com/a"})
    assert "example.com" in text and "find the heading" in text
    assert "refused" in tool.confirm_summary({"goal": "x", "start_url": "http://localhost/"})


@sync
async def test_run_streams_and_returns(monkeypatch):
    tool, ctx, _ = setup(monkeypatch, ScriptedModel([reply(call("wait_5_seconds")), reply("Example Domain")]))
    out = await tool.handler({"goal": "heading", "start_url": "https://example.com/"})
    assert out["ok"] and out["summary"] == "Example Domain" and out["pages"] == ["https://example.com/"]
    kinds = [m["t"] for m in ctx.sent]
    assert kinds[0] == "browse_open" and kinds[-1] == "browse_done" and "browse_frame" in kinds
    assert ctx.sent[-1]["ok"] is True


@sync
async def test_needs_user_is_returned(monkeypatch):
    tool, ctx, _ = setup(monkeypatch, ScriptedModel([reply("I will log in now", call("click_at", x=1, y=1))]))
    out = await tool.handler({"goal": "x", "start_url": "https://example.com/"})
    assert not out["ok"] and out["needs_user"]
    assert ctx.sent[-1]["t"] == "browse_done" and ctx.sent[-1]["ok"] is False


@sync
async def test_bad_arguments(monkeypatch):
    tool, ctx, _ = setup(monkeypatch, ScriptedModel([]))
    monkeypatch.delenv("FRIDAY_BROWSE_HOSTS", raising=False)
    assert "goal" in (await tool.handler({"goal": ""}))["error"]
    assert "goal" in (await tool.handler({"goal": "x" * 501, "start_url": "https://example.com/"}))["error"]
    assert "refused" in (await tool.handler({"goal": "x", "start_url": "http://127.0.0.1/"}))["error"]
    assert "start_url" in (await tool.handler({"goal": "x"}))["error"]
    assert ctx.sent == []


@sync
async def test_missing_playwright_is_readable(monkeypatch):
    tool, ctx, _ = setup(monkeypatch, ScriptedModel([]))

    @contextlib.asynccontextmanager
    async def broken(nav):
        raise runner.BrowserUnavailable(runner.INSTALL_HINT)
        yield

    monkeypatch.setattr(runner, "open_page", broken)
    out = await tool.handler({"goal": "x", "start_url": "https://example.com/"})
    assert "requirements-browse.txt" in out["error"] and ctx.sent == []


@sync
async def test_one_run_at_a_time_and_cancel_sends_done(monkeypatch):
    started = asyncio.Event()

    async def hang(contents):
        started.set()
        await asyncio.sleep(60)

    tool, ctx, _ = setup(monkeypatch, ScriptedModel([]))
    monkeypatch.setattr(tools, "make_decide", lambda: hang)
    async def run_first() -> dict:
        return await tool.handler({"goal": "x", "start_url": "https://example.com/"})

    first = asyncio.create_task(run_first())
    await started.wait()
    second = await tool.handler({"goal": "y", "start_url": "https://example.com/"})
    assert "already running" in second["error"]
    first.cancel()
    try:
        await first
    except asyncio.CancelledError:
        pass
    assert ctx.sent[-1]["t"] == "browse_done" and ctx.sent[-1]["ok"] is False


@sync
async def test_frames_are_throttled_and_small():
    ctx = FakeCtx()
    stream = tools.FrameStream(ctx, "r1")
    big = jpeg(900, noisy=True)
    assert len(big) > tools.MAX_FRAME_BYTES
    for i in range(10):
        await stream(big, f"n{i}")
    assert len(ctx.sent) == 1
    await stream.flush()
    assert len(ctx.sent) == 2 and ctx.sent[-1]["note"] == "n9"
    import base64

    assert len(base64.b64decode(ctx.sent[0]["jpeg_b64"])) <= tools.MAX_FRAME_BYTES


def test_key_names_are_normalised():
    assert runner.normalise_keys("ctrl+a") == "Control+a"
    assert runner.normalise_keys("Enter") == "Enter"
