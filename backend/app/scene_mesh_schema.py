# backend/app/scene_mesh_schema.py
"""Validation of the `mesh` scene props: `format`, `up`, `wire` and the `mesh` ranges of `fit`, `unit` and `opacity`."""

from app.scene_errors import SceneError

MESH_FORMATS = ("stl", "obj", "ply")
UP_AXES = ("y", "z")
MAX_FIT = 1000
MAX_UNIT = 1e6


def _is_real(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e9


def check_mesh_value(kind: str | None, name: str, v: object) -> bool:
    """Validate the props this module owns; returns True when `name` was handled here."""
    if name == "format":
        if v not in MESH_FORMATS:
            raise SceneError(f"format must be one of {list(MESH_FORMATS)}")
        return True
    if name == "up":
        if v not in UP_AXES:
            raise SceneError(f"up must be one of {list(UP_AXES)}")
        return True
    if name == "wire":
        if not isinstance(v, bool):
            raise SceneError("wire must be a boolean")
        return True
    if kind == "mesh" and name == "fit":
        if not (_is_real(v) and 0 < v <= MAX_FIT):  # type: ignore[operator]
            raise SceneError(f"fit must be a number above 0 and at most {MAX_FIT}")
        return True
    if kind == "mesh" and name == "unit":
        if not (_is_real(v) and 0 < v <= MAX_UNIT):  # type: ignore[operator]
            raise SceneError(f"unit must be a number above 0 and at most {MAX_UNIT:g}")
        return True
    if kind == "mesh" and name == "opacity":
        if not (_is_real(v) and 0 <= v <= 1):  # type: ignore[operator]
            raise SceneError("opacity must be a number from 0 to 1")
        return True
    return False
