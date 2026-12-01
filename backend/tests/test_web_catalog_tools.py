# backend/tests/test_web_catalog_tools.py
"""web_model_search / web_model_place, credits and the prompts (no network)."""

import asyncio
from typing import Any

from web_catalog_helpers import BIN, GLB, STL, api, net_of, page
from web_helpers import http_answer

from app import scene_schema
from app.agent.prompt import AGENT_PROMPT, CHAT_PROMPT
from app.assets.tools import register_asset_tools
from app.assets.web import http, search
from app.scene import SceneStore
from app.tools_friday.ctx import Ctx
from app.voice.prompt import SYSTEM_PROMPT as VOICE_PROMPT
from app.voice.tools import ToolRegistry


class Rig:
    def __init__(self, monkeypatch, *answers: bytes) -> None:
        self.sent: list[dict[str, Any]] = []
        # the `mesh` scene kind belongs to builder A3; this stands in for it so the placed object can be validated here
        monkeypatch.setitem(scene_schema.KIND_PROPS, "mesh", {"url", "format", "fit"})
        monkeypatch.setattr(scene_schema, "ALL_PROPS", scene_schema.ALL_PROPS | {"format"})
        self.registry = ToolRegistry()

        async def emit(msg: dict[str, Any]) -> None:
            self.sent.append(msg)
        self.ctx = Ctx(SceneStore(), emit)
        self.session = register_asset_tools(self.registry, self.ctx)
        self.net, self.fake = net_of(*answers)
        monkeypatch.setattr(http, "Net", lambda: self.net)
        monkeypatch.setattr(search, "Net", lambda: self.net)
        import app.assets.web.import_ as imp
        monkeypatch.setattr(imp, "Net", lambda: self.net)

    def call(self, name: str, **args: Any) -> dict[str, Any]:
        return asyncio.run(self.registry.tools[name].handler(args))


def test_tools_are_registered_long_and_when_idle():
    registry = ToolRegistry()
    register_asset_tools(registry, Ctx(SceneStore(), _noop))
    assert {"web_model_search", "web_model_place", "asset_find", "asset_place", "asset_credits"} <= registry.tools.keys()
    assert "English" in registry.tools["web_model_search"].description and "synonym" in registry.tools["web_model_search"].description


async def _noop(_msg: dict[str, Any]) -> None:
    return None


def test_search_tool_returns_handles_and_rejects_bad_input(monkeypatch):
    rig = Rig(monkeypatch, api(page("Left Humerus.stl")))
    out = rig.call("web_model_search", query="humerus")
    assert out["ok"] and out["results"][0]["handle"] == "commons:File:Left Humerus.stl"
    assert "error" in rig.call("web_model_search", query="  ") and "error" in rig.call("web_model_search", query="x", limit="many")


def test_place_stl_makes_a_mesh_object_with_credit(monkeypatch):
    rig = Rig(monkeypatch, api(page("Left Humerus.stl")), http_answer(200, BIN, STL))
    out = rig.call("web_model_place", handle="commons:File:Left Humerus.stl", fit=2, color="#e8dcc0", pos=[1, 0, 0], label="Humerus")
    assert out.get("ok"), out
    assert out["downloaded"] and "CC-BY-4.0" in out["credit"] and "A. Author" in out["credit"]
    obj = rig.ctx.scene.objects()[0]
    assert obj["kind"] == "mesh" and obj["format"] == "stl" and obj["url"] == f"/asset-models/{out['asset_id']}.stl"
    assert obj["fit"] == 2.0 and obj["color"] == "#e8dcc0" and obj["label"] == "Humerus" and obj["pos"] == [1.0, 0.0, 0.0]
    assert rig.sent[-1]["t"] == "assets" and rig.sent[-1]["items"][0]["license"] == "CC-BY-4.0"
    assert rig.session.credits()[0]["source_page"].startswith("https://commons.wikimedia.org/wiki/")
    assert any("Left Humerus" in line for line in rig.call("asset_credits")["credits"])


def test_place_glb_is_a_gltf_object_and_asset_id_reuses_the_file(monkeypatch):
    rig = Rig(monkeypatch, api(page("Cube.glb", lic="cc0")), http_answer(200, BIN, GLB))
    first = rig.call("web_model_place", handle="commons:File:Cube.glb")
    obj = rig.ctx.scene.objects()[0]
    assert obj["kind"] == "gltf" and obj["url"].endswith(".glb") and "format" not in obj and obj["fit"] == 1.0
    second = rig.call("web_model_place", asset_id=first["asset_id"])
    assert second["ok"] and not second["downloaded"] and len(rig.ctx.scene.objects()) == 2
    assert len({o["id"] for o in rig.ctx.scene.objects()}) == 2


def test_place_errors_are_clean(monkeypatch):
    rig = Rig(monkeypatch)
    assert "handle" in rig.call("web_model_place")["error"]
    assert "unknown or disabled" in rig.call("web_model_place", handle="sketchfab:abc")["error"]
    assert "not on disk" in rig.call("web_model_place", asset_id="w" + "1" * 20)["error"]
    assert "fit" in rig.call("web_model_place", handle="commons:File:A.stl", fit=0)["error"]
    assert "pos" in rig.call("web_model_place", handle="commons:File:A.stl", pos=[1])["error"]
    assert rig.ctx.scene.objects() == []


def test_asset_find_without_hit_points_to_web_search(monkeypatch):
    rig = Rig(monkeypatch)
    assert "web_model_search" in rig.call("asset_find", query="qqzzxx")["hint"]


def test_prompts_mention_web_models_and_workshop_fallback():
    assert "web_model_search" in AGENT_PROMPT and "model_*" in AGENT_PROMPT and "CAN find and download" in AGENT_PROMPT
    assert "web_model_search" in CHAT_PROMPT and "model_*" in CHAT_PROMPT and "CAN find and download" in CHAT_PROMPT
    assert "web_model_search" in VOICE_PROMPT and "web_model_place" in VOICE_PROMPT and "model_*" in VOICE_PROMPT
