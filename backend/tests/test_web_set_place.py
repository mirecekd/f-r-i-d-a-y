# backend/tests/test_web_set_place.py
"""Mesh bounding boxes, the shared scale of a set, and web_model_place_set with group parenting and credits (no network)."""

import asyncio
import struct
from typing import Any

import pytest
from web_catalog_helpers import api, net_of, page

from app import scene_schema
from app.assets.tools import register_asset_tools
from app.assets.web import http, import_, meshbox, search, set_place, sets_frame
from app.scene import SceneStore
from app.tools_friday.ctx import Ctx
from app.voice.tools import ToolRegistry
from app.webpages.urlguard import UrlRefused


def binary_stl(points: list[tuple[float, float, float]]) -> bytes:
    """One triangle per three points."""
    out = struct.pack("<80sI", b"h", len(points) // 3)
    for i in range(0, len(points), 3):
        out += struct.pack("<12x9fxx", *(c for p in points[i:i + 3] for c in p))
    return out


def tri(lo: float, hi: float) -> list[tuple[float, float, float]]:
    return [(lo, lo, lo), (hi, lo, lo), (lo, hi, hi)]


ASCII_STL = b"solid t\nfacet normal 0 0 1\nouter loop\nvertex -1 -2 -3\nvertex 4.5e0 0 0\nvertex 0 6 1\nendloop\nendfacet\nendsolid t\n"


def test_binary_and_ascii_stl_boxes():
    box = meshbox.read_box(binary_stl(tri(-5, 10)), "stl")
    assert box.lo == (-5, -5, -5) and box.hi == (10, 10, 10) and box.triangles == 1
    ascii_box = meshbox.read_box(ASCII_STL, "stl")
    assert ascii_box.lo == (-1, -2, -3) and ascii_box.hi == (4.5, 6, 1) and ascii_box.triangles == 1


def test_obj_and_ply_boxes():
    obj = b"v 0 0 0\nv 2 0 0\nv 0 3 -1\nf 1 2 3\n"
    assert meshbox.read_box(obj, "obj").size == (2, 3, 1)
    ply = b"ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\nproperty float y\nproperty float z\nelement face 1\nproperty list uchar int vertex_index\nend_header\n0 0 0\n4 0 0\n0 0 9\n3 0 1 2\n"
    box = meshbox.read_box(ply, "ply")
    assert box.size == (4, 0, 9) and box.triangles == 1
    head = b"ply\nformat binary_little_endian 1.0\nelement vertex 2\nproperty float x\nproperty float y\nproperty float z\nend_header\n"
    assert meshbox.read_box(head + struct.pack("<6f", 0, 1, 2, 3, 4, 5), "ply").hi == (3, 4, 5)


def test_oversize_and_unsupported_meshes_are_refused():
    huge = struct.pack("<80sI", b"h", meshbox.MAX_TRIANGLES + 1)
    with pytest.raises(UrlRefused, match="limit"):
        meshbox.read_box(huge, "stl")
    with pytest.raises(UrlRefused, match="not glb"):
        meshbox.read_box(b"glTF", "glb")
    with pytest.raises(UrlRefused, match="no triangles"):
        meshbox.read_box(struct.pack("<80sI", b"h", 0), "stl")


def test_shared_scale_keeps_the_size_ratio_and_centres_the_union():
    humerus = meshbox.MeshBox((-10, -10, 0), (10, 10, 300), 1)  # long bone, 300 units
    clavicle = meshbox.MeshBox((50, -10, 250), (60, 10, 400), 1)  # short bone elsewhere in the same frame
    unit, origin = sets_frame.shared_frame([humerus, clavicle], 6.0)
    assert unit == pytest.approx(6.0 / 400)
    assert origin == (25.0, 0.0, 200.0)
    # one scale: the humerus stays twice as long as the clavicle (300 vs 150)
    assert humerus.size[2] * unit / (clavicle.size[2] * unit) == pytest.approx(2.0)
    assert humerus.size[2] * unit == pytest.approx(4.5)
    with pytest.raises(UrlRefused):
        sets_frame.shared_frame([meshbox.MeshBox((0, 0, 0), (0, 0, 0), 1)], 6.0)


class Rig:
    def __init__(self, monkeypatch, *answers: bytes) -> None:
        self.sent: list[dict[str, Any]] = []
        self.registry = ToolRegistry()

        async def emit(msg: dict[str, Any]) -> None:
            self.sent.append(msg)

        self.ctx = Ctx(SceneStore(), emit)
        self.session = register_asset_tools(self.registry, self.ctx)
        self.net, self.fake = net_of(*answers)
        monkeypatch.setattr(http, "Net", lambda: self.net)
        monkeypatch.setattr(search, "Net", lambda: self.net)
        monkeypatch.setattr(import_, "Net", lambda: self.net)

    def call(self, name: str, **args: Any) -> dict[str, Any]:
        return asyncio.run(self.registry.tools[name].handler(args))


def two_part_rig(monkeypatch) -> Rig:
    from web_helpers import http_answer
    long_bone, short_bone = binary_stl(tri(0, 300)), binary_stl(tri(100, 250))
    return Rig(monkeypatch,
               api(page("BodyParts3D Humerus.stl", size=len(long_bone))), http_answer(200, "model/stl", long_bone),
               api(page("BodyParts3D Clavicle.stl", size=len(short_bone))), http_answer(200, "model/stl", short_bone))


def test_place_set_uses_one_unit_and_origin_under_one_group(monkeypatch):
    monkeypatch.setattr(set_place, "IMPORT_PARALLEL", 1)  # the scripted fake network answers in call order
    rig = two_part_rig(monkeypatch)
    out = rig.call("web_model_place_set", handles=["commons:File:BodyParts3D Humerus.stl", "commons:File:BodyParts3D Clavicle.stl"],
                   fit_total=6, pos=[1, 0, 0], label_prefix="Right arm")
    assert out["ok"] and out["same_frame"] is True and out["unit"] == pytest.approx(6 / 300) and out["origin"] == [150.0, 150.0, 150.0]
    assert [p["triangles"] for p in out["parts"]] == [1, 1] and all(p["license"] == "CC-BY-4.0" for p in out["parts"])
    ops = [o for m in rig.sent if m["t"] == "scene" for o in m["ops"]]
    group, *meshes = [o["obj"] for o in ops]
    assert group["id"] == out["group_id"] and group["id"].startswith("set:") and group["kind"] == "group" and group["pos"] == [1.0, 0.0, 0.0]
    assert len(meshes) == 2 and {m["parent"] for m in meshes} == {group["id"]}
    assert {m["unit"] for m in meshes} == {out["unit"]} and {tuple(m["origin"]) for m in meshes} == {(150.0, 150.0, 150.0)}
    assert all("fit" not in m and m["up"] == "z" and m["label"].startswith("Right arm ") for m in meshes)
    for op in ops:
        scene_schema.check_op(op)
    assert rig.session.web is not None and len(rig.session.web.credits()) == 2 and len(out["credits"]) == 2


def test_place_set_validates_input_and_refuses_gltf(monkeypatch):
    rig = Rig(monkeypatch)
    for bad in ({"handles": []}, {"handles": [1]}, {"handles": ["x"], "fit_total": 0}, {"handles": ["x"], "pos": [1]},
                {"handles": ["x"], "color": 5}):
        assert "error" in rig.call("web_model_place_set", **bad)
    assert "error" in rig.call("web_model_place_set", handles=["nonsense"])


def test_mesh_unit_and_origin_validate():
    base = {"id": "m", "kind": "mesh", "url": "/asset-models/a.stl", "format": "stl"}
    scene_schema.check_op({"op": "add", "obj": {**base, "unit": 0.02, "origin": [1, 2, 3]}})
    for bad in ({"unit": 0}, {"unit": -1}, {"unit": "x"}, {"unit": True}, {"origin": [1, 2]}, {"origin": "a"}):
        with pytest.raises(scene_schema.SceneError):
            scene_schema.check_op({"op": "add", "obj": {**base, **bad}})
    with pytest.raises(scene_schema.SceneError):
        scene_schema.check_op({"op": "add", "obj": {"id": "b", "kind": "box", "unit": 1}})


def test_malformed_meshes_from_the_internet_are_refused_not_crashing():
    import pytest

    from app.assets.web.meshbox import read_box
    from app.webpages.urlguard import UrlRefused

    bad = [
        (b"ply\nformat ascii 1.0\nelement vertex\nend_header\n", "ply"),
        (b"ply\nformat ascii 1.0\nelement vertex abc\nproperty float x\nproperty float y\nproperty float z\nend_header\n", "ply"),
        (b"ply\nformat ascii 1.0\nelement vertex 2\nproperty float x\nproperty float y\nproperty float z\nend_header\n1 2\n", "ply"),
        (b"solid x\nfacet normal 0 0 0\nvertex 1 2 q\nendfacet\nendsolid\n", "stl"),
    ]
    for body, ext in bad:
        with pytest.raises(UrlRefused):
            read_box(body, ext)
