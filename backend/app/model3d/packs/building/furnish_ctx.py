# backend/app/model3d/packs/building/furnish_ctx.py
"""Room contexts for furnishing: polygon, edges with inward normals, door and window openings of one normalised storey."""

import math
from typing import Any

from app.model3d.packs.building.furnish_geom import DOOR_SIDE, WINDOW_ZONE, Opening, Point, RoomCtx, merged_edges, strip
from app.model3d.packs.building.geom import seg_param
from app.model3d.packs.building.openings import resolve
from app.model3d.packs.building.walls import wall_list

DOOR_CLEAR = 0.9  # free depth in front of a door (swing plus standing room), m
DEFAULT_HALF_T = 0.1


def door_zone(o: Opening, depth: float = DOOR_CLEAR) -> list[Point]:
    """The swing rectangle of a door: its width plus a side margin, `depth` metres into the room."""
    half = o.width / 2 + DOOR_SIDE
    return strip(o.centre, o.u, o.n, -half, half, 0.0, depth)


def window_zone(o: Opening) -> list[Point]:
    """The strip in front of a window that tall items must not block."""
    return strip(o.centre, o.u, o.n, -o.width / 2, o.width / 2, 0.0, WINDOW_ZONE)


def _half_thickness(walls: list[dict[str, Any]]) -> Any:
    def half_t(a: Point, b: Point) -> float:
        mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]
        best, found = 0.05, DEFAULT_HALF_T
        for w in walls:
            t, dist = seg_param(mid, w["a"], w["b"])
            if 0 <= t <= 1 and dist <= best:
                best, found = dist, w["thickness"] / 2
        return found

    return half_t


def _place(room: RoomCtx, centre: Point, width: float, sill: float, kind: str) -> Opening | None:
    """An opening on the room edge that holds `centre`, or None when the opening is on another room."""
    best: tuple[float, Any] | None = None
    for e in room.edges:
        t, dist = seg_param(centre, e.a, e.b)
        if -0.01 <= t * e.length / max(e.length, 1e-9) <= 1.01 and dist <= e.half_t + 0.03 and (best is None or dist < best[0]):
            best = (dist, e)
    if best is None:
        return None
    e = best[1]
    t = seg_param(centre, e.a, e.b)[0]
    on_edge = [e.a[0] + (e.b[0] - e.a[0]) * t, e.a[1] + (e.b[1] - e.a[1]) * t]
    return Opening(kind, on_edge, width, sill, e.u, e.n)


def room_contexts(storey: dict[str, Any]) -> list[RoomCtx]:
    """A RoomCtx per room of a normalised storey; every opening is attached to the room(s) whose edge it sits on."""
    walls = wall_list(storey)
    half_t = _half_thickness(walls)
    ctxs = [RoomCtx(r["id"], r["name"], [list(p) for p in r["polygon"]], merged_edges([list(p) for p in r["polygon"]], half_t),
                    float(storey["height"])) for r in storey["rooms"]]
    by_id = {w["id"]: w for w in walls}
    for wid, items in resolve(storey, walls).items():
        w = by_id[wid]
        for o in items:
            k = (o["offset"] + o["width"] / 2) / w["length"]
            centre = [w["a"][0] + (w["b"][0] - w["a"][0]) * k, w["a"][1] + (w["b"][1] - w["a"][1]) * k]
            for room in ctxs:
                placed = _place(room, centre, o["width"], o["sill"], o["kind"])
                if placed is not None and math.isfinite(placed.width):
                    room.openings.append(placed)
    return ctxs
