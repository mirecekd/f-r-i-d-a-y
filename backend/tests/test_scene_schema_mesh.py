# backend/tests/test_scene_schema_mesh.py
import pytest

from app.scene_schema import SceneError, check_op


def _mesh(**props):
    return {"op": "add", "obj": {"id": "m", "kind": "mesh", "url": "/asset-models/a1.stl", "format": "stl", **props}}


def test_mesh_accepts_valid_props():
    check_op(_mesh())
    check_op(_mesh(fit=1000, up="y", wire=True, color="#44ccff", opacity=0.5))
    check_op({"op": "add", "obj": {"id": "m", "kind": "mesh", "url": "https://example.org/x.ply"}})
    check_op({"op": "set", "id": "m", "props": {"fit": 3, "up": "z", "format": "obj"}})


@pytest.mark.parametrize("bad", [
    {"format": "fbx"},
    {"format": "STL"},
    {"format": 3},
    {"fit": 0},
    {"fit": -1},
    {"fit": 1000.5},
    {"fit": "2"},
    {"fit": True},
    {"up": "x"},
    {"up": 1},
    {"wire": "yes"},
    {"opacity": 1.5},
    {"opacity": -0.1},
    {"url": "relative/a.stl"},
    {"url": 5},
    {"bogus": 1},
])
def test_mesh_rejects_bad_props(bad):
    with pytest.raises(SceneError):
        check_op(_mesh(**bad))


def test_mesh_props_not_allowed_on_other_kinds():
    for prop, val in (("format", "stl"), ("up", "z"), ("wire", True)):
        with pytest.raises(SceneError):
            check_op({"op": "add", "obj": {"id": "b", "kind": "box", prop: val}})
