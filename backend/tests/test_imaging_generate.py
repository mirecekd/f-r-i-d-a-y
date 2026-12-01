# backend/tests/test_imaging_generate.py
"""image_generate: text to image with zero input images, validation, desk placement, blocked content (Gemini faked)."""

import asyncio
from types import SimpleNamespace

import pytest

from app.imaging import gemini_image, generate
from app.imaging.gemini_image import ImagingError
from app.imaging.tools import register_imaging_tools
from app.model3d.session import ModelSession
from app.vision import store
from app.voice.tools import ToolRegistry
from tests.imaging_helpers import FakeCtx
from tests.vision_helpers import png_bytes


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def fake_gen(monkeypatch):
    calls = []

    async def fake(images, prompt, model=None, aspect=None):
        calls.append({"n": len(images), "prompt": prompt, "model": model, "aspect": aspect})
        return "gemini-3.1-flash-image", png_bytes((64, 48), "#ffffff"), "image/png"

    monkeypatch.setattr(generate, "generate_image", fake)
    return calls


def test_generates_stores_derived_emits_and_places(fake_gen):
    ctx = FakeCtx()
    res = run(generate.generate_picture(ctx, "a unicorn", "flat illustration", "16:9"))
    assert res["ok"] and res["placed"] is True and res["url"].startswith("/api/uploads/")
    meta = store.load_meta(res["image_id"])
    assert meta and meta["derived"] == {"derived_from": [], "instruction": "a unicorn", "operation": "generate",
                                         "model": "gemini-3.1-flash-image"}
    assert fake_gen[0]["n"] == 0 and fake_gen[0]["aspect"] == "16:9"
    assert "a unicorn" in fake_gen[0]["prompt"] and "flat illustration" in fake_gen[0]["prompt"] and "16:9" in fake_gen[0]["prompt"]
    kinds = [m["t"] for m in ctx.msgs]
    assert kinds[0] == "image_ready" and ctx.msgs[0]["id"] == res["image_id"] and "scene" in kinds
    assert any(res["image_id"] in str(o) for o in ctx.scene.objects())


def test_place_false_keeps_the_desk_untouched(fake_gen):
    ctx = FakeCtx()
    res = run(generate.generate_picture(ctx, "a cat", place=False))
    assert res["ok"] and res["placed"] is False and fake_gen[0]["aspect"] == "1:1"
    assert [m["t"] for m in ctx.msgs] == ["image_ready"] and not ctx.scene.objects()


@pytest.mark.parametrize("prompt,style,aspect,needle", [
    ("", None, None, "prompt is empty"),
    ("   ", None, None, "prompt is empty"),
    ("x" * 1501, None, None, "1500"),
    ("a cat", "s" * 201, None, "style is longer"),
    ("a cat", None, "5:4", "unknown aspect"),
])
def test_validation_errors_are_readable(fake_gen, prompt, style, aspect, needle):
    res = run(generate.generate_picture(FakeCtx(), prompt, style, aspect))
    assert needle in res["error"] and not fake_gen


def test_blocked_content_gives_readable_error(monkeypatch):
    async def blocked(images, prompt, model=None, aspect=None):
        raise ImagingError("the request was blocked by the model's safety filter (SAFETY)")

    monkeypatch.setattr(generate, "generate_image", blocked)
    ctx = FakeCtx()
    res = run(generate.generate_picture(ctx, "something"))
    assert "safety filter" in res["error"] and not ctx.msgs


def test_gemini_call_works_without_input_images(monkeypatch):
    seen = {}

    class Models:
        async def list(self):
            async def gen():
                yield SimpleNamespace(name="models/gemini-3.1-flash-image")
            return gen()

        async def generate_content(self, model, contents, config):
            seen.update(n=len(contents), aspect=config.image_config.aspect_ratio)
            part = SimpleNamespace(inline_data=SimpleNamespace(data=b"img", mime_type="image/png"), text=None)
            return SimpleNamespace(prompt_feedback=None, candidates=[SimpleNamespace(finish_reason=None, content=SimpleNamespace(parts=[part]))])

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.delenv("FRIDAY_IMAGE_MODEL", raising=False)
    monkeypatch.setattr(gemini_image.genai, "Client", lambda api_key: SimpleNamespace(aio=SimpleNamespace(models=Models())))
    assert run(gemini_image.generate_image([], "a unicorn", aspect="9:16"))[1] == b"img"
    assert seen == {"n": 1, "aspect": "9:16"}


def test_tool_is_registered_long_and_when_idle():
    reg = ToolRegistry()
    ctx = FakeCtx()
    register_imaging_tools(reg, ctx, ModelSession(ctx), lambda: "m")
    tool = reg.tools["image_generate"]
    assert tool.long and tool.scheduling == "WHEN_IDLE" and tool.parameters["required"] == ["prompt"]
    assert "2D picture" in tool.description and "Not for plans" in tool.description
