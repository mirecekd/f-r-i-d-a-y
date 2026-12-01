# backend/app/model3d/packs/building/furnish_geom.py
"""Geometry for furnishing and its review: room context (edges, normals, door and window zones) and oriented boxes. Metres, plan x/y."""

import math
from dataclasses import dataclass, field
from typing import Any

from app.model3d.packs.building.geom import area, edges, seg_param

Point = list[float]
WALL_GAP = 0.02  # distance between a wall face and the back of an item
DOOR_SIDE = 0.05  # keep-out margin beside a door leaf
WINDOW_ZONE = 0.6  # depth in front of a window kept free of tall items


@dataclass
class Edge:
    a: Point
    b: Point
    length: float
    u: Point  # unit vector a -> b
    n: Point  # unit vector pointing into the room
    half_t: float  # half the wall thickness


@dataclass
class Opening:
    kind: str
    centre: Point
    width: float
    sill: float
    u: Point
    n: Point


@dataclass
class RoomCtx:
    id: str
    name: str
    poly: list[Point]
    edges: list[Edge]
    height: float
    openings: list[Opening] = field(default_factory=list)

    @property
    def area(self) -> float:
        return area(self.poly)

    @property
    def centroid(self) -> Point:
        return [sum(p[0] for p in self.poly) / len(self.poly), sum(p[1] for p in self.poly) / len(self.poly)]

    def doors(self) -> list[Opening]:
        return [o for o in self.openings if o.kind == "door"]


def box(centre: Point, w: float, d: float, rot_deg: float) -> list[Point]:
    """Corners of an item of width w (local x) and depth d (local z, front is +z); rot as in the furniture spec."""
    r = math.radians(rot_deg)
    ex, ez = (math.cos(r), math.sin(r)), (-math.sin(r), math.cos(r))
    return [
        [centre[0] + sx * w / 2 * ex[0] + sz * d / 2 * ez[0], centre[1] + sx * w / 2 * ex[1] + sz * d / 2 * ez[1]]
        for sx, sz in ((-1, -1), (1, -1), (1, 1), (-1, 1))
    ]


def facing(rot_deg: float) -> Point:
    r = math.radians(rot_deg)
    return [-math.sin(r), math.cos(r)]


def rot_for(n: Point) -> float:
    """Rotation (degrees) of an item whose front looks along the unit vector n."""
    return math.degrees(math.atan2(-n[0], n[1]))


def strip(origin: Point, u: Point, n: Point, u0: float, u1: float, n0: float, n1: float) -> list[Point]:
    return [
        [origin[0] + u[0] * s + n[0] * t, origin[1] + u[1] * s + n[1] * t]
        for s, t in ((u0, n0), (u1, n0), (u1, n1), (u0, n1))
    ]


def overlap(p: list[Point], q: list[Point], tol: float = 0.005) -> bool:
    """True when two convex quadrilaterals overlap by more than `tol` (separating axis test)."""
    for poly in (p, q):
        for a, b in edges(poly):
            ax = (b[1] - a[1], a[0] - b[0])
            norm = math.hypot(*ax) or 1.0
            pa = [(c[0] * ax[0] + c[1] * ax[1]) / norm for c in p]
            pb = [(c[0] * ax[0] + c[1] * ax[1]) / norm for c in q]
            if max(pa) <= min(pb) + tol or max(pb) <= min(pa) + tol:
                return False
    return True


def inside(pt: Point, poly: list[Point]) -> bool:
    x, y = pt
    hit = False
    for a, b in edges(poly):
        if (a[1] > y) != (b[1] > y) and x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]):
            hit = not hit
    return hit


def in_room(pt: Point, room: RoomCtx, slack: float = 0.005) -> bool:
    """Inside the polygon and clear of every wall face (the polygon edges are wall centre lines)."""
    return inside(pt, room.poly) and all(
        seg_param(pt, e.a, e.b)[1] >= e.half_t - slack or not 0 <= seg_param(pt, e.a, e.b)[0] <= 1 for e in room.edges
    )


def corner_inside(quad: list[Point], poly: list[Point]) -> bool:
    """A polygon vertex strictly inside the quad (a reflex corner poking into an item)."""
    return any(inside(v, quad) and all(seg_param(v, a, b)[1] > 0.01 for a, b in edges(quad)) for v in poly)


def quad_fits(quad: list[Point], room: RoomCtx) -> bool:
    return all(in_room(c, room) for c in quad) and not corner_inside(quad, room.poly)


def merged_edges(poly: list[Point], half_t: Any) -> list[Edge]:
    """Polygon edges with collinear neighbours merged; `half_t(a, b)` gives the half wall thickness of a segment."""
    sa = sum(a[0] * b[1] - b[0] * a[1] for a, b in edges(poly))
    runs: list[list[Point]] = []
    for a, b in edges(poly):
        if math.dist(a, b) < 1e-6:
            continue
        if runs:
            pa, pb = runs[-1]
            if (
                abs((pb[0] - pa[0]) * (b[1] - a[1]) - (pb[1] - pa[1]) * (b[0] - a[0]))
                < 1e-6 * math.dist(pa, pb) * math.dist(a, b)
                and (pb[0] - pa[0]) * (b[0] - a[0]) + (pb[1] - pa[1]) * (b[1] - a[1]) > 0
            ):
                runs[-1] = [pa, b]
                continue
        runs.append([a, b])
    out = []
    for a, b in runs:
        ln = math.dist(a, b)
        u = [(b[0] - a[0]) / ln, (b[1] - a[1]) / ln]
        out.append(Edge(a, b, ln, u, [-u[1], u[0]] if sa > 0 else [u[1], -u[0]], half_t(a, b)))
    return out
