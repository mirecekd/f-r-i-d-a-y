# backend/tests/test_furnish_tool.py
import asyncio

import pytest

from app.model3d.tools import register_model_tools
from app.scene import SceneStore
from app.tools_friday import Ctx
from app.voice.tools import ToolRegistry

SPEC = {"storeys": [{"name": "G", "rooms": [{"id": "bed", "name": "Bedroom", "rect": [0, 0, 3, 4]}, {"id": "gar", "name": "Garage", "rect": [3, 0, 3, 4]}],
                     "openings": [{"room": "bed", "side": "s", "kind": "door", "offset": 1}]}]}


@pytest.fixture
def reg(tmp_path, monkeypatch):
    monkeypatch.setenv("FRIDAY_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FRIDAY_HOUSE_TOOLS", "1")

    async def emit(msg):
        pass

    registry = ToolRegistry()
    register_model_tools(registry, Ctx(SceneStore(), emit))
    return registry


async def call(reg, name, **args):
    return await reg.tools[name].handler(args)


def test_building_furnish_adds_items_is_idempotent_and_undoable(reg):
    async def go():
        await call(reg, "pack_generate", pack="building", spec=SPEC, model="flat")
        count = (await call(reg, "model_get", model="flat"))["model"]
        first = await call(reg, "building_furnish", model="flat")
        assert first["ok"] and first["added"] >= 4 and first["rooms"].keys() == {"bed"} and first["skipped"] == []
        again = await call(reg, "building_furnish", model="flat")
        assert again["added"] == 0
        grown = (await call(reg, "model_get", model="flat"))["model"]
        assert len(grown) > len(count) and "bed" in grown
        await call(reg, "model_undo", model="flat")
        assert (await call(reg, "model_get", model="flat"))["model"] == count

    asyncio.run(go())


def test_building_furnish_unknown_model_is_an_error(reg):
    assert "error" in asyncio.run(call(reg, "building_furnish", model="nope"))
