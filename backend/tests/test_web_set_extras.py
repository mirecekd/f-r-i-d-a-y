# backend/tests/test_web_set_extras.py
"""Extras of a part set: validation, rotation maths, one frame with the mesh parts, anchors and gaps (no network)."""

import math

import pytest
from test_web_set_place import two_part_rig
from web_catalog_helpers import page

from app import scene_schema
from app.assets.web import set_anchors, set_place
from app.assets.web.meshbox import MeshBox
from app.assets.web.set_extras import MAX_EXTRAS, build_extra, extra_corners, parse_extras
from app.assets.web.set_geom import euler_xyz_y_to, to_scene

HUMERUS = "commons:File:BodyParts3D Humerus.stl"
CLAVICLE = "commons:File:BodyParts3D Clavicle.stl"


def rotate(euler: tuple[float, float, float], v: tuple[float, float, float]) -> tuple[float, float, float]:
    """three.js Euler XYZ: matrix = Rx * Ry * Rz applied to v."""
    x, y, z = euler
    v = (v[0] * math.cos(z) - v[1] * math.sin(z), v[0] * math.sin(z) + v[1] * math.cos(z), v[2])
    v = (v[0] * math.cos(y) + v[2] * math.sin(y), v[1], -v[0] * math.sin(y) + v[2] * math.cos(y))
    return (v[0], v[1] * math.cos(x) - v[2] * math.sin(x), v[1] * math.sin(x) + v[2] * math.cos(x))


@pytest.mark.parametrize("direction", [(1, 0, 0), (0, 1, 0), (0, 0, 1), (0, -1, 0), (1, 1, 1), (-1, 2, -3), (0, 0, -1)])
def test_rotation_turns_the_local_y_axis_onto_the_direction(direction):
    n = math.sqrt(sum(c * c for c in direction))
    got = rotate(euler_xyz_y_to(direction), (0, 1, 0))
    assert got == pytest.approx(tuple(c / n for c in direction), abs=1e-9)


def test_source_z_up_maps_to_scene_y_up_like_the_mesh_kind():
    assert to_scene((1, 2, 3)) == (1, 3, -2)
    assert to_scene((1, 2, 3), "y") == (1, 2, 3)


def capsule(**kw):
    return {
        "id": "radius",
        "shape": "capsule",
        "from": [0, 0, 0],
        "to": [0, 0, 100],
        "radius": 10,
        "label": "Radius",
        **kw,
    }


def test_validation_errors():
    assert parse_extras(None) == [] and len(parse_extras([capsule()])) == 1
    bad = [
        "x",
        [capsule(shape="sphere")],
        [capsule(radius=0)],
        [capsule(radius=-1)],
        [capsule(radius=51)],
        [capsule(**{"from": [0, 0]})],
        [capsule(**{"to": [0, 0, float("nan")]})],
        [capsule(**{"to": [0, 0, 1e7]})],
        [capsule(**{"to": [0, 0, 0]})],
        [capsule(label="x" * 81)],
        [capsule(), capsule()],
        [capsule(id="")],
        [capsule(color=5)],
        [capsule(shape="tapered")],
        [capsule(shape="box", **{"to": [5, 5, 0]})],
        [capsule(id=str(i)) for i in range(MAX_EXTRAS + 1)],
        [5],
        [capsule(radius=True)],
    ]
    for raw in bad:
        with pytest.raises(ValueError):
            parse_extras(raw)
    assert parse_extras([capsule(radius=50)])[0].radius == 50  # exactly half the length is allowed


def test_each_shape_builds_valid_scene_objects_in_the_set_group():
    unit, origin = 0.01, (10.0, 20.0, 30.0)
    items = [
        capsule(id="c"),
        capsule(id="t", shape="tapered", radius_to=5),
        capsule(id="b", shape="box", **{"to": [10, 20, 30]}),
    ]
    for e in parse_extras(items):
        objs = build_extra(e, "set:abc", unit, origin, None)
        assert objs and all(o["parent"] == "set:abc" and o["id"].startswith("set:abc:" + e.id) for o in objs)
        for o in objs:
            scene_schema.check_op({"op": "add", "obj": o})
    cap = build_extra(parse_extras([capsule(id="c")])[0], "g", unit, origin, "#fff")
    assert [o["kind"] for o in cap] == ["cylinder", "sphere", "sphere"] and cap[0]["color"] == "#fff"
    # the capsule axis runs along source z = scene y: body length 80 = 100 - 2 * 10, centre z 50 -> y (50 - 30) * unit
    assert cap[0]["scale"] == pytest.approx([0.2, 0.8, 0.2]) and cap[0]["pos"] == pytest.approx([-0.1, 0.2, 0.2])


def test_anchors_and_corners():
    box = MeshBox((0, 0, 0), (10, 20, 300), 7)
    a = set_anchors.anchors_of(box)
    assert a["axis"] == "z" and a["length"] == 300 and a["end_a"] == [5, 10, 0] and a["end_b"] == [5, 10, 300]
    gap = set_anchors.gaps_of(["radius", "ulna"], ["humerus", "hand"])
    assert (
        gap["missing"] == ["radius", "ulna"]
        and "humerus.end_b and hand.end_a" in gap["text"]
        and set_anchors.gaps_of([], ["a"]) == {}
    )
    lo, hi = extra_corners(parse_extras([capsule()])[0])
    assert lo == (-10, -10, -10) and hi == (10, 10, 110)


def test_place_set_with_extras_shares_group_unit_and_origin(monkeypatch):
    monkeypatch.setattr(set_place, "IMPORT_PARALLEL", 1)
    rig = two_part_rig(monkeypatch)
    extra = {
        "id": "bridge",
        "shape": "tapered",
        "from": [150, 150, 300],
        "to": [150, 150, 450],
        "radius": 10,
        "radius_to": 5,
        "label": "Bridge",
    }
    out = rig.call(
        "web_model_place_set",
        handles=[HUMERUS, CLAVICLE],
        fit_total=6,
        extras=[extra, capsule(id="cap", **{"from": [0, 0, 0], "to": [0, 0, 60]})],
    )
    assert out["ok"] and "approximation" in out["note"] and [e["id"] for e in out["extras"]] == ["bridge", "cap"]
    # the union grows to the extras by their conservative radius margin (10): z -10..460
    assert out["union_box"]["lo"] == [-10, -10, -10] and out["union_box"]["hi"] == [300, 300, 460]
    assert out["unit"] == pytest.approx(6 / 470)
    ops = [o for m in rig.sent if m["t"] == "scene" for o in m["ops"]]
    group = ops[0]["obj"]
    meshes = [o["obj"] for o in ops if o["obj"]["kind"] == "mesh"]
    extras = [o["obj"] for o in ops if o["obj"]["kind"] not in ("mesh", "group")]
    assert len(meshes) == 2 and extras and {o["parent"] for o in meshes + extras} == {group["id"]}
    assert {m["unit"] for m in meshes} == {out["unit"]} and {tuple(m["origin"]) for m in meshes} == {
        tuple(out["origin"])
    }
    lathe = next(o for o in extras if o["kind"] == "lathe")
    assert [c for point in lathe["profile"] for c in point] == pytest.approx(
        [10 * out["unit"], 0, 5 * out["unit"], 150 * out["unit"]]
    )
    ox, oy, oz = out["origin"]
    assert lathe["pos"] == pytest.approx(
        [(150 - ox) * out["unit"], (300 - oz) * out["unit"], -(150 - oy) * out["unit"]]
    )
    for op in ops:
        scene_schema.check_op(op)
    humerus = next(p for p in out["parts"] if "Humerus" in p["title"])
    assert (
        humerus["bbox"]["lo"] == [0, 0, 0]
        and humerus["anchors"]["length"] == 300
        and humerus["bbox"]["hi"] == [300, 300, 300]
    )


def test_place_set_rejects_bad_extras_before_downloading(monkeypatch):
    rig = two_part_rig(monkeypatch)
    out = rig.call("web_model_place_set", handles=[HUMERUS], extras=[capsule(radius=-3)])
    assert "error" in out and "radius" in out["error"]


def test_dry_run_measures_without_placing(monkeypatch):
    monkeypatch.setattr(set_place, "IMPORT_PARALLEL", 1)
    rig = two_part_rig(monkeypatch)
    out = rig.call("web_model_place_set", handles=[HUMERUS, CLAVICLE], dry_run=True)
    assert out["dry_run"] and len(out["parts"]) == 2 and out["union_box"]["hi"] == [300, 300, 300]
    assert not rig.sent and rig.ctx.scene.objects() == []


def test_mirror_scales_the_group_and_stays_valid(monkeypatch):
    monkeypatch.setattr(set_place, "IMPORT_PARALLEL", 1)
    rig = two_part_rig(monkeypatch)
    out = rig.call("web_model_place_set", handles=[HUMERUS, CLAVICLE], mirror="x", extras=[capsule()])
    ops = [o for m in rig.sent if m["t"] == "scene" for o in m["ops"]]
    assert out["mirrored"] == "x" and ops[0]["obj"]["scale"] == [-1, 1, 1]
    for op in ops:
        scene_schema.check_op(op)
    assert "error" in rig.call("web_model_place_set", handles=[HUMERUS], mirror="y")


def test_side_preference_and_mirror_offer():
    from test_web_sets import hit

    from app.assets.web import sets_logic

    both = {"humerus": [hit("Left Humerus.stl"), hit("Right Humerus.stl")]}
    assert sets_logic.choose(["humerus"], both, side="right")[0][0].side == "right"
    assert sets_logic.choose(["humerus"], both, side="left")[0][0].side == "left"
    only_left = {"hand": [hit("BodyParts3D Hand (left).stl")], "humerus": [hit("BodyParts3D Humerus.stl")]}
    picks = sets_logic.choose(["hand", "humerus"], only_left, side="right")[0]
    offer = set_anchors.mirror_hint("right", [(p.term, p.side) for p in picks if p.hit])
    assert offer["other_side_only"] == ["hand"] and "mirror 'x'" in offer["text"]
    assert (
        set_anchors.mirror_hint("any", [("hand", "left")]) == {}
        and set_anchors.mirror_hint("right", [("a", "right"), ("b", "none")]) == {}
    )


def test_a_scan_from_another_frame_is_a_gap_not_a_part(monkeypatch):
    import asyncio

    from app.assets.web import commons, sets

    async def fake_search(source, net, query, limit):
        q = query.lower()
        known = {
            "humerus": "BodyParts3D Humerus.stl",
            "scapula": "BodyParts3D Scapula.stl",
            "clavicle": "BodyParts3D Clavicle.stl",
            "radius": "Human radius.stl",
        }
        name = next((v for k, v in known.items() if k in q), None)
        return [commons.hit_of(page(name, artist="Someone Else" if "radius" in q else "Tokyo"))] if name else []

    async def no_category(source, net, name, limit=500):
        return []

    monkeypatch.setattr(commons, "search", fake_search)
    monkeypatch.setattr(commons, "category_files", no_category)
    out = asyncio.run(sets.find_set(["humerus", "scapula", "clavicle", "radius"]))
    assert out["out_of_frame"] == ["radius"] and len(out["handles"]) == 3 and "radius" in out["gaps"]["missing"]
    assert next(p for p in out["parts"] if p["term"] == "radius")["in_frame"] is False and "warning" not in out


def test_set_tool_reports_gaps_and_validates_side(monkeypatch):
    import asyncio

    from app.assets.web import commons, set_tools, sets

    async def fake_search(source, net, query, limit):
        return [] if "radius" in query.lower() else [commons.hit_of(page("BodyParts3D Humerus.stl"))]

    async def no_category(source, net, name, limit=500):
        return []

    monkeypatch.setattr(commons, "search", fake_search)
    monkeypatch.setattr(commons, "category_files", no_category)
    out = asyncio.run(sets.find_set(["humerus", "radius", "ulna"]))
    assert (
        out["gaps"]["missing"] == ["radius", "ulna"]
        and "humerus.end_b and humerus.end_a" in out["gaps"]["text"]
        and out["wanted_side"] == "right"
    )
    assert "error" in asyncio.run(set_tools.web_model_set({"query_terms": ["a"], "side": "up"}))


def test_prompts_mention_the_extras_loop():
    from app.agent.prompt import AGENT_PROMPT, CHAT_PROMPT
    from app.voice.prompt import SYSTEM_PROMPT

    for prompt in (AGENT_PROMPT, CHAT_PROMPT, SYSTEM_PROMPT):
        assert "extras" in prompt
