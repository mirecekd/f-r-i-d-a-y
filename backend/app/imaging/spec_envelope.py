# backend/app/imaging/spec_envelope.py
"""One envelope from room outlines: shared corners and walls, small gaps closed, large gaps and overlaps reported."""

from typing import Any

from app.imaging.spec_geometry import snap_shared
from app.imaging.spec_overlap import overlap_area
from app.model3d.packs.building.geom import Point, bbox

VERTEX_M = 0.20  # corners of different rooms closer than this become one corner
WALL_M = 0.15  # parallel walls of neighbours closer than this become the same wall (overlap or flush)
GAP_CLOSE_M = 0.35  # an air gap up to this is closed (each wall moves half of it, so never more than 0.175 m)
GAP_REPORT_MAX_M = 3.0  # wider gaps between facing walls are reported, up to this width
MAX_MOVE_M = 0.35  # no wall ever moves further than this from where the outline put it
MIN_COMMON_M = 0.3  # facing walls must run side by side for this long to count as neighbours
ALIGN_REACH_M = 0.2  # flush walls of rooms that meet end to end are aligned when this close
OVERLAP_M2 = 0.3
AXIS_TOL_M = 0.05  # an edge this close to vertical or horizontal is treated as such
Edge = tuple[int, int, int, int, int]  # (room, first corner, second corner, coordinate that is constant: 0 = x, 1 = y, outward sign)


def _turn(poly: list[Point]) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1], strict=True))


def _edges(polys: list[list[Point]]) -> list[Edge]:
    """Axis-aligned edges of every outline with the sign of the side that faces away from the room."""
    out: list[Edge] = []
    for i, poly in enumerate(polys):
        turn = 1 if _turn(poly) > 0 else -1
        for a in range(len(poly)):
            b = (a + 1) % len(poly)
            dx, dy = poly[b][0] - poly[a][0], poly[b][1] - poly[a][1]
            if abs(dx) <= AXIS_TOL_M and abs(dy) >= MIN_COMMON_M:
                out.append((i, a, b, 0, turn * (1 if dy > 0 else -1)))  # east edge of a positive-turn outline runs down the page
            elif abs(dy) <= AXIS_TOL_M and abs(dx) >= MIN_COMMON_M:
                out.append((i, a, b, 1, -turn * (1 if dx > 0 else -1)))  # north edge runs right, outward is y negative
    return out


def _live(polys: list[list[Point]], e: Edge) -> tuple[float, float, float]:
    """(constant coordinate, low, high along the edge) from the outlines as they are now."""
    i, a, b, c, _ = e
    pa, pb = polys[i][a], polys[i][b]
    pos = (pa[c] + pb[c]) / 2
    return pos, min(pa[1 - c], pb[1 - c]), max(pa[1 - c], pb[1 - c])


def _move(polys: list[list[Point]], origin: list[list[Point]], e: Edge, target: float) -> bool:
    i, a, b, c, _ = e
    if any(abs(target - origin[i][k][c]) > MAX_MOVE_M + 1e-9 for k in (a, b)):
        return False
    polys[i][a][c] = polys[i][b][c] = target
    return True


def _blocked(polys: list[list[Point]], skip: tuple[int, int], c: int, p0: float, p1: float, lo: float, hi: float) -> bool:
    """True when another room's box reaches into the strip between two facing walls."""
    for k, poly in enumerate(polys):
        if k in skip:
            continue
        box = bbox(poly)
        s0, s1, t0, t1 = box[c], box[c + 2], box[1 - c], box[3 - c]
        if s1 > min(p0, p1) + 1e-6 and s0 < max(p0, p1) - 1e-6 and t1 > lo + 1e-6 and t0 < hi - 1e-6:
            return True
    return False


def _pairs(polys: list[list[Point]]) -> list[tuple[Edge, Edge]]:
    es = _edges(polys)
    return [(p, q) for n, p in enumerate(es) for q in es[n + 1:] if p[0] != q[0] and p[3] == q[3]]


def _align(polys: list[list[Point]], origin: list[list[Point]]) -> None:
    for p, q in _pairs(polys):
        (pp, p0, p1), (qp, q0, q1) = _live(polys, p), _live(polys, q)
        common = min(p1, q1) - max(p0, q0)
        if p[4] == -q[4]:  # facing walls: a gap closes, a thin overlap merges
            sep = (qp - pp) * p[4]
            if common >= MIN_COMMON_M and sep != 0 and -WALL_M <= sep <= GAP_CLOSE_M:
                mid = (pp + qp) / 2
                if abs(mid - pp) <= MAX_MOVE_M and abs(mid - qp) <= MAX_MOVE_M and _move(polys, origin, p, mid):
                    _move(polys, origin, q, mid)
        elif 0 < abs(qp - pp) <= WALL_M and common >= -ALIGN_REACH_M:  # flush walls of neighbours
            mid = (pp + qp) / 2
            if _move(polys, origin, p, mid):
                _move(polys, origin, q, mid)


def _gaps(polys: list[list[Point]], names: list[str]) -> list[dict[str, Any]]:
    found: dict[tuple[int, int], float] = {}
    for p, q in _pairs(polys):
        if p[4] != -q[4]:
            continue
        (pp, p0, p1), (qp, q0, q1) = _live(polys, p), _live(polys, q)
        lo, hi, sep = max(p0, q0), min(p1, q1), (qp - pp) * p[4]
        if hi - lo >= MIN_COMMON_M and GAP_CLOSE_M < sep <= GAP_REPORT_MAX_M and not _blocked(polys, (p[0], q[0]), p[3], pp, qp, lo, hi):
            key = (p[0], q[0])
            found[key] = min(sep, found.get(key, sep))
    return [{"rooms": [names[i], names[j]], "gap_m": round(g, 2)} for (i, j), g in found.items()]


def envelope(polys: list[list[Point]], names: list[str]) -> tuple[list[list[Point]], list[dict[str, Any]], list[dict[str, Any]]]:
    """(outlines, gaps, overlaps): corners within 0.20 m shared, parallel walls within 0.15 m made one wall, air gaps up to 0.35 m
    closed by moving both walls half way (no wall moves more than 0.35 m), then every remaining gap wider than that between facing
    walls and every overlap above 0.3 m2 is listed by room name for the notes."""
    work = [[list(p) for p in poly] for poly in snap_shared(polys, VERTEX_M)]
    origin = [[list(p) for p in poly] for poly in polys]
    _align(work, origin)
    work = snap_shared(work, 1e-6)
    overlaps = [{"rooms": [names[i], names[j]], "area_m2": a}
                for i in range(len(work)) for j in range(i + 1, len(work)) if (a := overlap_area(work[i], work[j])) > OVERLAP_M2]
    return work, _gaps(work, names), overlaps
