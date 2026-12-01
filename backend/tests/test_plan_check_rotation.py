# backend/tests/test_plan_check_rotation.py
"""plan_check compares against the same upright image the analysis read, with the plan model (vision calls faked)."""

import asyncio
import io

from PIL import Image

from app.imaging import house
from app.imaging.plan_check import loop
from app.imaging.tools_house import register_house_tools
from app.model3d.tools import register_model_tools
from app.vision.upload import ingest
from app.voice.tools import ToolRegistry
from tests.imaging_helpers import FakeCtx
from tests.vision_helpers import png_bytes


def test_the_check_sends_the_rotated_plan_and_uses_the_plan_model(monkeypatch):
    seen: dict = {}

    async def fake_pick(pinned, pdf=False):
        seen["pinned"] = pinned
        return "gemini-3-pro-test"

    async def fake_ask(system, content, model, parse):
        seen.setdefault("models", []).append(model)
        return {"degrees": 90, "confidence": 0.9}

    async def fake_compare(source, model_png, spec, model_for, mime="image/jpeg"):
        seen["source_size"] = Image.open(io.BytesIO(source)).size
        return {"verdict": "good", "defects": [], "dimensions": [], "unknown": [], "source_is_floor_plan": True}

    monkeypatch.setattr(house, "pick_model", fake_pick)
    monkeypatch.setattr(house, "ask_json", fake_ask)
    monkeypatch.setattr(loop, "compare", fake_compare)

    async def go():
        ctx = FakeCtx()
        reg = ToolRegistry()
        models = register_model_tools(reg, ctx)
        register_house_tools(reg, models, lambda: "claude-agent")
        meta = await ingest(png_bytes((600, 400)), "plan.png", "image/png")
        built = await reg.tools["pack_generate"].handler({"pack": "building", "model": "house", "spec": {
            "storeys": [{"name": "G", "rooms": [{"id": "a", "name": "A", "rect": [0, 0, 4, 3]}]}]}})
        assert "error" not in built
        return await loop.refine_from_plan(reg, models, "house", [meta["id"]], lambda: "claude-agent")

    res = asyncio.run(go())
    assert res["ok"] and res["verdicts"] == ["good"] and res["rotation_degrees"] == 90
    assert seen["pinned"] == "claude-agent" and set(seen["models"]) == {"gemini-3-pro-test"}
    assert seen["source_size"] == (400, 600)  # the 600 x 400 scan turned upright
