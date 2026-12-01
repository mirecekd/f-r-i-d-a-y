# backend/app/imaging/spec_geometry.py
"""Plan geometry helpers for room outlines read from an image: validity, snapping of shared walls, rectangle detection."""

import math

from app.model3d.packs.building.geom import Point, area, edges, seg_param

SNAP_M = 0.15
MIN_AREA_M2 = 0.5


def _cross(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _crosses(p: Point, q: Point, r: Point, s: Point) -> bool:
    return _cross(p, q, r) * _cross(p, q, s) < 0 and _cross(r, s, p) * _cross(r, s, q) < 0


def self_intersects(poly: list[Point]) -> bool:
    ring = edges(poly)
    return any(_crosses(*ring[i], *ring[j]) for i in range(len(ring)) for j in range(i + 2, len(ring)) if not (i == 0 and j == len(ring) - 1))


def clean(poly: list[Point]) -> list[Point]:
    """Consecutive duplicate corners removed."""
    out = [p for i, p in enumerate(poly) if p != poly[i - 1]]
    return out if len(out) > 1 else poly


def problem(poly: list[Point]) -> str | None:
    """Why an outline cannot be a room, or None."""
    if len(poly) < 3:
        return "fewer than 3 distinct corners"
    if self_intersects(poly):
        return "it crosses itself"
    if area(poly) < MIN_AREA_M2:
        return f"area below {MIN_AREA_M2} m2"
    return None


def snap_shared(polys: list[list[Point]], tol: float = SNAP_M) -> list[list[Point]]:
    """Corners of different rooms within `tol` m (default 0.15) become one point, then a corner within `tol` of another room's wall
    is moved onto that wall, so neighbouring rooms share their walls."""
    centres: list[Point] = []
    snapped = []
    for poly in polys:
        row = []
        for p in poly:
            c = next((c for c in centres if math.dist(c, p) <= tol), None)
            if c is None:
                centres.append(list(p))
                c = centres[-1]
            row.append(list(c))
        snapped.append(row)
    out = []
    for i, poly in enumerate(snapped):
        others = [e for j, other in enumerate(snapped) if j != i for e in edges(other)]
        row = []
        for p in poly:
            best = min(((d, a, b, t) for a, b in others for t, d in [seg_param(p, a, b)] if 0 < t < 1 and d <= tol), default=None, key=lambda h: h[0])
            if best is not None and best[0] > 1e-6:
                _, a, b, t = best
                p = [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
            row.append(p)
        out.append(row)
    return out


def as_rect(poly: list[Point], tol: float = 0.02) -> list[float] | None:
    """[x, y, w, d] when the outline is an axis-aligned rectangle (within `tol` metres), else None."""
    if len(poly) != 4:
        return None
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    if all(min(abs(p[0] - x0), abs(p[0] - x1)) <= tol and min(abs(p[1] - y0), abs(p[1] - y1)) <= tol for p in poly) and area(poly) > 0.9 * (x1 - x0) * (y1 - y0):
        return [round(x0, 3), round(y0, 3), round(x1 - x0, 3), round(y1 - y0, 3)]
    return None


_SIDE_DIRECTION = {"n": (0.0, -1.0), "e": (1.0, 0.0), "s": (0.0, 1.0), "w": (-1.0, 0.0)}


def edge_for_side(poly: list[Point], side: str) -> tuple[int, float] | None:
    """(edge index, length) of the outline edge that faces `side` (n up the page, e right) most; the longest wins a tie."""
    direction = _SIDE_DIRECTION.get(side)
    if direction is None or len(poly) < 3:
        return None
    turn = 1.0 if sum(a[0] * b[1] - b[0] * a[1] for a, b in edges(poly)) > 0 else -1.0
    best: tuple[float, float, int] | None = None
    for i, (a, b) in enumerate(edges(poly)):
        length = math.dist(a, b)
        if length == 0:
            continue
        facing = turn * ((b[1] - a[1]) * direction[0] - (b[0] - a[0]) * direction[1]) / length
        if best is None or (round(facing, 3), length) > (round(best[0], 3), best[1]):
            best = (facing, length, i)
    return None if best is None else (best[2], best[1])
