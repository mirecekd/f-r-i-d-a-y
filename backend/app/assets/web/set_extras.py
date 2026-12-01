# backend/app/assets/web/set_extras.py
"""Procedural fill-ins of a part set: `extras` [{id, shape, from, to, radius?, radius_to?, label, color?}] in SOURCE units become scene objects of the SAME group."""

import math
from dataclasses import dataclass
from typing import Any

from app.assets.web.set_geom import Vec, euler_xyz_y_to, length, sub
from app.assets.web.set_geom import to_scene as _to_scene

MAX_EXTRAS = 12
MAX_SOURCE = 1e7
SHAPES = ("capsule", "tapered", "box")
DEFAULT_EXTRA_COLOR = "#7fb8d8"  # distinct from the scans so a stand-in is recognisable
SEGMENTS = 24


@dataclass(frozen=True)
class Extra:
    id: str
    shape: str
    a: Vec
    b: Vec
    radius: float
    radius_to: float
    label: str
    color: str | None


def _real(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and abs(v) < MAX_SOURCE


def _point(item: dict[str, Any], key: str, who: str) -> Vec:
    v = item.get(key)
    if not (isinstance(v, list) and len(v) == 3 and all(_real(x) for x in v)):
        raise ValueError(f"{who}: {key} must be [x, y, z] finite numbers with |v| below {MAX_SOURCE:g}")
    return (float(v[0]), float(v[1]), float(v[2]))


def _radius(item: dict[str, Any], key: str, who: str) -> float:
    v = item.get(key)
    if not (_real(v) and v > 0):  # type: ignore[operator]
        raise ValueError(f"{who}: {key} must be a number above 0 and below {MAX_SOURCE:g}")
    return float(v)  # type: ignore[arg-type]


def _parse_one(item: object, seen: set[str]) -> Extra:
    if not isinstance(item, dict):
        raise ValueError("every extra must be an object {id, shape, from, to, ...}")
    xid = item.get("id")
    who = f"extra {xid!r}"
    if not (isinstance(xid, str) and 0 < len(xid) <= 40) or xid in seen:
        raise ValueError(f"{who}: id must be a unique string of 1 to 40 characters")
    shape = item.get("shape")
    if shape not in SHAPES:
        raise ValueError(f"{who}: shape must be one of {list(SHAPES)}")
    a, b = _point(item, "from", who), _point(item, "to", who)
    span = length(sub(b, a))
    if not span > 0:
        raise ValueError(f"{who}: from and to must differ")
    radius = radius_to = 0.0
    if shape != "box":
        radius = _radius(item, "radius", who)
        radius_to = _radius(item, "radius_to", who) if shape == "tapered" else radius
    if shape == "capsule" and radius > 0.5 * span:
        raise ValueError(f"{who}: radius {radius:g} is more than half the length {span:g}; use a smaller radius")
    if shape == "box" and any(a[i] == b[i] for i in range(3)):
        raise ValueError(f"{who}: box corners must differ on every axis")
    label, color = item.get("label", xid), item.get("color")
    if not isinstance(label, str) or len(label) > 80:
        raise ValueError(f"{who}: label must be a string of at most 80 characters")
    if color is not None and not (isinstance(color, str) and len(color) <= 32):
        raise ValueError(f"{who}: color must be a short string such as '#7fb8d8'")
    return Extra(xid, shape, a, b, radius, radius_to, label, color)


def parse_extras(raw: object) -> list[Extra]:
    """Validated extras; raises ValueError with a message for the model."""
    if raw is None:
        return []
    if not (isinstance(raw, list) and len(raw) <= MAX_EXTRAS):
        raise ValueError(f"extras must be a list of at most {MAX_EXTRAS} items")
    out: list[Extra] = []
    for item in raw:
        out.append(_parse_one(item, {e.id for e in out}))
    return out


def extra_corners(e: Extra) -> tuple[Vec, Vec]:
    """Conservative axis-aligned box of the extra in source units (lo, hi)."""
    r = max(e.radius, e.radius_to) if e.shape != "box" else 0.0
    lo = tuple(min(e.a[i], e.b[i]) - r for i in range(3))
    hi = tuple(max(e.a[i], e.b[i]) + r for i in range(3))
    return (lo[0], lo[1], lo[2]), (hi[0], hi[1], hi[2])


def _scene(p: Vec, unit: float, origin: Vec, up: str) -> list[float]:
    """Source point to group-local scene position: the same `unit * (R_up * (p - origin))` the mesh parts use."""
    q = _to_scene(sub(p, origin), up)
    return [q[0] * unit, q[1] * unit, q[2] * unit]


def _mid(a: Vec, b: Vec) -> Vec:
    return ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2)


def _toward(a: Vec, b: Vec, d: float) -> Vec:
    n = length(sub(b, a))
    return (a[0] + (b[0] - a[0]) * d / n, a[1] + (b[1] - a[1]) * d / n, a[2] + (b[2] - a[2]) * d / n)


def build_extra(
    e: Extra, group_id: str, unit: float, origin: Vec, set_color: str | None, up: str = "z"
) -> list[dict[str, Any]]:
    """Scene objects (capsule: cylinder plus two spheres; tapered: lathe; box: box), all parented to the set group."""
    oid = f"{group_id}:{e.id}"
    base: dict[str, Any] = {"parent": group_id, "color": e.color or set_color or DEFAULT_EXTRA_COLOR}
    rot = list(euler_xyz_y_to(_to_scene(sub(e.b, e.a), up)))
    if e.shape == "box":
        size = [abs(c) * unit for c in _to_scene(sub(e.b, e.a), up)]
        return [
            {
                "id": oid,
                "kind": "box",
                **base,
                "label": e.label,
                "pos": _scene(_mid(e.a, e.b), unit, origin, up),
                "scale": size,
            }
        ]
    span = length(sub(e.b, e.a))
    if e.shape == "tapered":
        profile = [[e.radius * unit, 0.0], [e.radius_to * unit, span * unit]]
        return [
            {
                "id": oid,
                "kind": "lathe",
                **base,
                "label": e.label,
                "pos": _scene(e.a, unit, origin, up),
                "rot": rot,
                "profile": profile,
                "segments": SEGMENTS,
                "cap": True,
            }
        ]
    tip_a, tip_b = _toward(e.a, e.b, e.radius), _toward(e.b, e.a, e.radius)
    diameter = 2 * e.radius * unit
    out: list[dict[str, Any]] = []
    if span - 2 * e.radius > 1e-9 * span:
        out.append(
            {
                "id": oid,
                "kind": "cylinder",
                **base,
                "label": e.label,
                "pos": _scene(_mid(e.a, e.b), unit, origin, up),
                "rot": rot,
                "scale": [diameter, (span - 2 * e.radius) * unit, diameter],
            }
        )
    for suffix, tip in (("a", tip_a), ("b", tip_b)):
        cap = {
            "id": f"{oid}:{suffix}",
            "kind": "sphere",
            **base,
            "pos": _scene(tip, unit, origin, up),
            "scale": diameter,
        }
        if not out and suffix == "a":
            cap["label"] = e.label
        out.append(cap)
    return out
