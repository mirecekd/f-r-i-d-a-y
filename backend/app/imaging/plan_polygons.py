# backend/app/imaging/plan_polygons.py
"""Parse the room outlines and printed dimension lines a vision model read from a plan (image units 0..1000 per axis)."""

from typing import Any

MAX_VERTICES = 24
MAX_DIMS = 6
UNITS = 1000.0


def _num(v: Any) -> float | None:
    ok = isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e6
    return float(v) if ok else None


def point(v: Any) -> list[int] | None:
    """[x, y] clamped to 0..1000 and rounded; None when it is not two numbers."""
    if not (isinstance(v, (list, tuple)) and len(v) == 2):
        return None
    x, y = _num(v[0]), _num(v[1])
    return None if x is None or y is None else [round(min(max(x, 0.0), UNITS)), round(min(max(y, 0.0), UNITS))]


def parse_polygon(v: Any) -> list[list[int]] | None:
    """The outline of one room: 3..24 points; None when missing, too long or not made of [x, y] numbers."""
    if not isinstance(v, list) or not 3 <= len(v) <= MAX_VERTICES:
        return None
    pts = [point(p) for p in v]
    return None if any(p is None for p in pts) else [p for p in pts if p is not None]


def parse_printed_dims(v: Any) -> list[dict[str, Any]]:
    """Up to 6 {value_mm, p1, p2}: a printed dimension and the two image points of its dimension line."""
    out = []
    for d in v if isinstance(v, list) else []:
        if not isinstance(d, dict):
            continue
        value, p1, p2 = _num(d.get("value_mm")), point(d.get("p1")), point(d.get("p2"))
        if value is not None and 100 <= value <= 100000 and p1 and p2 and p1 != p2:
            out.append({"value_mm": value, "p1": p1, "p2": p2})
    return out[:MAX_DIMS]
