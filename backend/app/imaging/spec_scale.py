# backend/app/imaging/spec_scale.py
"""Metres per pixel of a plan image: from every printed dimension line and printed room size that agree, else from the outer size."""

import statistics
from typing import Any

from app.imaging.plan_check.label_scales import label_scales
from app.imaging.plan_check.scale_agreement import Agreement, Candidate, agree
from app.imaging.plan_polygons import UNITS

MIN_LINE_PX = 20.0


def _px(p: list[int], size: tuple[int, int]) -> tuple[float, float]:
    return p[0] * size[0] / UNITS, p[1] * size[1] / UNITS


def line_candidates(dims: list[dict[str, Any]], size: tuple[int, int]) -> list[Candidate]:
    """One candidate per printed dimension line that is at least 20 px long (metres per pixel; the length breaks ties)."""
    out = []
    for n, d in enumerate(dims, 1):
        (x1, y1), (x2, y2) = _px(d["p1"], size), _px(d["p2"], size)
        length = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        if length >= MIN_LINE_PX:
            out.append(Candidate("line", f"dimension line {n} ({d['value_mm']:g} mm)", d["value_mm"] / 1000 / length, length))
    return out


def scale_from_dims(dims: list[dict[str, Any]], size: tuple[int, int]) -> tuple[float, int] | None:
    """(metres per pixel, number of agreeing lines) from the printed dimension lines alone; None without a usable line."""
    got = agree(line_candidates(dims, size))
    return (got.scale, len(got.members)) if got else None


def scale_by_agreement(
    dims: list[dict[str, Any]], rooms: list[dict[str, Any]], size: tuple[int, int]
) -> tuple[Agreement, list[str]] | None:
    """The winning cluster over the dimension lines AND the room sizes printed inside the rooms, plus the notes to show:
    what was used, `scale_agreement`, the outliers and `scale_confidence: low` when too few candidates agree."""
    lines = line_candidates(dims, size)
    labels = [Candidate("label", f"printed size of {name}", s, 0.0) for name, s in label_scales(rooms, size)]
    got = agree(lines + labels)
    if got is None:
        return None
    used = {k: sum(c.kind == k for c in got.members) for k in ("line", "label")}
    notes = [
        f"scale {got.scale * 1000:.2f} m per 1000 px from {used['line']} printed dimension line(s) and "
        f"{used['label']} printed room size(s); scale_agreement {got.fraction:.2f}"
    ]
    if got.outliers and not used["line"] and lines:
        notes.append("the dimension lines contradict the sizes printed in the rooms and were not used")
    elif got.outliers:
        notes.append("outside the agreeing group: " + "; ".join(f"{c.name} ({c.ratio * 1000:.2f})" for c in got.outliers[:6]))
    if got.low:
        notes.append("scale_confidence: low (the printed dimensions do not agree; check the scale against the plan)")
    return got, notes


def fallback_scale(analysis: dict[str, Any], boxes: list[tuple[float, float]], notes: list[str]) -> float | None:
    """Metres per pixel from the printed outer size, else from the stated room sizes; None when neither exists."""
    w, d = max(b[0] for b in boxes), max(b[1] for b in boxes)
    printed = analysis.get("printed_outer")
    if printed and w > 0 and d > 0:
        pairs = [(printed[0] / w, printed[1] / d), (printed[1] / w, printed[0] / d)]
        pair = min(pairs, key=lambda p: abs(p[0] / p[1] - 1))
        notes.append("scale from the printed outer size (no usable dimension lines)")
        return sum(pair) / 2
    sized = [
        ((r["width_m"] * r["depth_m"]) ** 0.5 / (b[0] * b[1]) ** 0.5)
        for r, b in zip(analysis["storeys"][0]["rooms"], boxes, strict=True)
        if r.get("width_m") and r.get("depth_m") and b[0] > 0 and b[1] > 0
    ]
    if sized:
        notes.append("scale from the stated room sizes (no dimension lines, no printed outer size)")
        return statistics.median(sized)
    return None
