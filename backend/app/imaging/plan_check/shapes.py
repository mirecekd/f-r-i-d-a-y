# backend/app/imaging/plan_check/shapes.py
"""Top-down plan shapes (rooms, walls, openings) read from the parts a building pack model already holds (metres, plan x/y)."""

import math
from dataclasses import dataclass, field
from typing import Any

from app.model3d.model import Model, Part
from app.model3d.packs.building.geom import bbox

Point = tuple[float, float]


@dataclass
class PlanShapes:
    storey: str = ""
    rooms: list[dict[str, Any]] = field(default_factory=list)  # {id, name, polygon}
    walls: list[tuple[Point, Point, float]] = field(default_factory=list)  # a, b, thickness
    openings: list[tuple[Point, Point, str]] = field(default_factory=list)  # a, b, 'door'|'window'

    def bounds(self) -> tuple[float, float, float, float]:
        pts = [p for r in self.rooms for p in r["polygon"]] + [p for w in self.walls for p in w[:2]]
        return bbox([[x, y] for x, y in pts]) if pts else (0.0, 0.0, 1.0, 1.0)


def storey_groups(model: Model) -> list[Part]:
    """Storey groups, lowest first."""
    return sorted((p for p in model.parts.values() if p.props.get("kind") == "storey"), key=lambda p: p.pos[1])


def _segment(p: Part, length: float) -> tuple[Point, Point]:
    theta = -p.rot[1]  # the pack stores yaw = -atan2(dy, dx)
    ux, uy = math.cos(theta) * length / 2, math.sin(theta) * length / 2
    return (p.pos[0] - ux, p.pos[2] - uy), (p.pos[0] + ux, p.pos[2] + uy)


def _floor_polygon(p: Part) -> list[tuple[float, float]]:
    if p.kind == "extrude" and isinstance(p.geom.get("outline"), list):
        return [(float(q[0]), float(q[1])) for q in p.geom["outline"]]
    sx, sz = p.scale[0], p.scale[2]
    x, z = p.pos[0], p.pos[2]
    return [(x - sx / 2, z - sz / 2), (x + sx / 2, z - sz / 2), (x + sx / 2, z + sz / 2), (x - sx / 2, z + sz / 2)]


def read_shapes(model: Model, storey: str | None = None) -> PlanShapes:
    """Shapes of one storey (default: the lowest). Raises ValueError when the model has no building storey."""
    groups = storey_groups(model)
    if not groups:
        raise ValueError("the model has no building storeys")
    head = next((g for g in groups if g.id == f"storey-{storey}"), groups[0])
    sid = head.props.get("storey", head.id)
    out = PlanShapes(storey=str(sid))
    names = {
        p.props.get("room"): p.name
        for p in model.parts.values()
        if p.props.get("storey") == sid and p.props.get("kind") == "labels"
    }
    for p in model.parts.values():
        if p.props.get("storey") != sid:
            continue
        kind = p.props.get("kind")
        if kind == "floor" and p.kind in ("box", "extrude"):
            rid = str(p.props.get("room", p.id))
            out.rooms.append({"id": rid, "name": names.get(rid) or p.name, "polygon": _floor_polygon(p)})
        elif kind == "walls" and p.kind == "group" and "length" in p.props:
            piece = next((c for c in model.children(p.id) if c.kind == "box"), None)
            a, b = _segment(p, float(p.props["length"]))
            out.walls.append((a, b, float(piece.scale[2]) if piece else 0.2))
        elif kind == "openings" and p.kind == "group" and p.props.get("opening") in ("door", "window"):
            a, b = _segment(p, float(p.props.get("width", 0.9)))
            out.openings.append((a, b, str(p.props["opening"])))
    return out
