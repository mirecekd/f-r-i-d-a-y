# backend/app/imaging/spec_overlap.py
"""Area shared by two room outlines (grid sampling, 10 cm cells: enough to tell a wall-thickness overlap from a real one)."""

from app.model3d.packs.building.geom import Point, bbox, edges

CELL_M = 0.1


def contains(poly: list[Point], x: float, y: float) -> bool:
    """Even-odd ray test of the point (x, y) against the outline."""
    inside = False
    for (x1, y1), (x2, y2) in edges(poly):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) / (y2 - y1) * (x2 - x1):
            inside = not inside
    return inside


def overlap_area(a: list[Point], b: list[Point]) -> float:
    """m2 covered by both outlines, rounded to 0.1 m2 (0.0 when their boxes do not overlap)."""
    ax0, ay0, ax1, ay1 = bbox(a)
    bx0, by0, bx1, by1 = bbox(b)
    x0, y0, x1, y1 = max(ax0, bx0), max(ay0, by0), min(ax1, bx1), min(ay1, by1)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    nx, ny = max(1, round((x1 - x0) / CELL_M)), max(1, round((y1 - y0) / CELL_M))
    cw, ch = (x1 - x0) / nx, (y1 - y0) / ny
    hits = sum(
        1 for i in range(nx) for j in range(ny)
        if contains(a, x0 + (i + 0.5) * cw, y0 + (j + 0.5) * ch) and contains(b, x0 + (i + 0.5) * cw, y0 + (j + 0.5) * ch)
    )
    return round(hits * cw * ch, 1)
