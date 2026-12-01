# backend/app/imaging/plan_check/label_scales.py
"""The scale the room sizes printed inside the rooms imply."""

from typing import Any

from app.imaging.plan_polygons import UNITS

LABEL_CONFIDENCE = 0.9


def label_scales(rooms: list[dict[str, Any]], size: tuple[int, int]) -> list[tuple[str, float]]:
    """(room name, metres per pixel) of rooms whose printed width and depth were read from labels: the outline box against the print."""
    out = []
    for r in rooms:
        poly = r.get("polygon")
        if not poly or r.get("dimension_source") != "label" or (r.get("dimension_confidence") or 0) < LABEL_CONFIDENCE:
            continue
        w = (max(p[0] for p in poly) - min(p[0] for p in poly)) * size[0] / UNITS
        d = (max(p[1] for p in poly) - min(p[1] for p in poly)) * size[1] / UNITS
        if r.get("width_m") and r.get("depth_m") and w > 0 and d > 0:
            out.append((r["name"], (r["width_m"] / w * r["depth_m"] / d) ** 0.5))
    return out
