# backend/app/model3d/packs/building/furnish_layout.py
"""Furnishing state of one room: placed items and the collision, door swing, window and walking-path checks for a new one."""

from dataclasses import dataclass, field
from typing import Any

from app.model3d.packs.building.furnish_ctx import door_zone, window_zone
from app.model3d.packs.building.furnish_geom import Edge, Point, RoomCtx, box, facing, overlap, quad_fits, strip
from app.model3d.packs.building.furnish_path import PathCheck


@dataclass
class Placed:
    rule: dict[str, Any]
    size: list[float]  # width, depth, height
    centre: Point
    rot: float
    quad: list[Point]
    zone: list[Point] | None  # clear floor kept in front of the item
    edge: Edge | None = None
    s: float = 0.0  # offset of the item's left side along `edge`


def front_zone(centre: Point, rot: float, w: float, d: float, depth: float) -> list[Point] | None:
    if depth <= 0:
        return None
    f = facing(rot)
    origin = [centre[0] + f[0] * d / 2, centre[1] + f[1] * d / 2]
    return strip(origin, [f[1], -f[0]], f, -w / 2, w / 2, 0.0, depth)


@dataclass
class Layout:
    room: RoomCtx
    items: list[Placed] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.path = PathCheck(self.room)
        self.doors = [door_zone(o) for o in self.room.doors()]
        self.windows = [(window_zone(o), o.sill) for o in self.room.openings if o.kind == "window"]

    def free(self, quad: list[Point]) -> bool:
        """True when `quad` overlaps no placed item and no door swing."""
        return not any(overlap(quad, z) for z in self.doors) and not any(overlap(quad, p.quad) for p in self.items)

    def make(self, rule: dict[str, Any], size: list[float], centre: Point, rot: float, edge: Edge | None = None, s: float = 0.0) -> Placed | None:
        """The item placed at `centre` when it fits the room and every rule, else None."""
        w, d, h = size
        quad = box(centre, w, d, rot)
        zone = front_zone(centre, rot, w, d, rule.get("front", 0.0))
        if not quad_fits(quad, self.room) or not self.free(quad):
            return None
        if any(overlap(quad, z) and h > sill for z, sill in self.windows):
            return None
        if any(p.zone and overlap(quad, p.zone) for p in self.items) or (zone and any(overlap(zone, p.quad) for p in self.items)):
            return None
        if rule.get("keep_path", True) and not self.path.clear([p.quad for p in self.items] + [quad]):
            return None
        return Placed(rule, size, centre, rot, quad, zone, edge, s)
