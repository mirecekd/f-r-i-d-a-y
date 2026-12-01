# backend/app/imaging/spec_polygons.py
"""Room layout from the outlines the vision model read on the plan: metres from printed dimension lines, shared walls."""

from typing import Any

from app.imaging import spec_geometry as geo
from app.imaging.plan_check.frames import image_to_plan
from app.imaging.plan_polygons import UNITS
from app.imaging.spec_envelope import envelope
from app.imaging.spec_scale import fallback_scale, scale_by_agreement
from app.model3d.packs.building.geom import area, bbox
from app.model3d.packs.building.spec import slug

MAX_FOOTPRINT_M = 100.0
OUTLINES_USED = "Layout from room outlines read on the plan"


def _px(p: list[int], size: tuple[int, int]) -> tuple[float, float]:
    return p[0] * size[0] / UNITS, p[1] * size[1] / UNITS


def polygon_layout(
    analysis: dict[str, Any], notes: dict[str, list[str]], used_ids: set[str]
) -> list[dict[str, Any]] | None:
    """Rooms of the ground storey as {**room, id, name, rect, polygon?} in metres (plan x east, y down the page, from 0, 0), or
    None when the outlines cannot be used; the reason is added to `notes['layout']` (the stacking layout then runs)."""
    rooms = analysis["storeys"][0]["rooms"]
    if not any(r.get("polygon") for r in rooms):
        return None  # nothing was read from an image: the stacking layout is the normal path, no note
    raw_size = analysis.get("image_size")
    size: tuple[int, int] | None = (int(raw_size[0]), int(raw_size[1])) if raw_size else None
    why = ""
    if size is None:
        why = "the plan image size is unknown"
    elif any(not r.get("polygon") for r in rooms):
        missing = [r["name"] for r in rooms if not r.get("polygon")]
        why = f"no outline for {', '.join(missing[:4])}"
    if why:
        notes["layout"].append(f"Room outlines not used ({why}); rooms are stacked from their sizes instead.")
        return None
    assert size is not None
    px = [[_px(p, size) for p in r["polygon"]] for r in rooms]
    boxes = [
        (
            bbox([list(p) for p in ring])[2] - bbox([list(p) for p in ring])[0],
            bbox([list(p) for p in ring])[3] - bbox([list(p) for p in ring])[1],
        )
        for ring in px
    ]
    info: list[str] = []
    chosen = scale_by_agreement(analysis.get("printed_dims") or [], rooms, size)
    if chosen:
        scale = chosen[0].scale
        info += chosen[1]
    else:
        scale = fallback_scale(analysis, boxes, info)
    if not scale:
        notes["layout"].append(
            "Room outlines not used (no scale: no dimension lines, printed size or room sizes); rooms are stacked instead."
        )
        return None
    polys = [
        geo.clean([list(p) for p in image_to_plan(ring, 0, size, scale, flip_y=False)]) for ring in px
    ]  # upright image, spec y runs down
    bad = next(((r["name"], p) for r, poly in zip(rooms, polys, strict=True) if (p := geo.problem(poly))), None)
    if bad:
        notes["layout"].append(
            f"Room outlines not used (outline of {bad[0]}: {bad[1]}); rooms are stacked from their sizes instead."
        )
        return None
    polys, gaps, overlaps = envelope(polys, [r["name"] for r in rooms])
    span = max(p[0] for poly in polys for p in poly) - min(p[0] for poly in polys for p in poly)
    depth = max(p[1] for poly in polys for p in poly) - min(p[1] for poly in polys for p in poly)
    if not (1.0 <= min(span, depth) and max(span, depth) <= MAX_FOOTPRINT_M):
        notes["layout"].append(
            f"Room outlines not used (footprint {span:.1f} x {depth:.1f} m is implausible); rooms are stacked instead."
        )
        return None
    x0, y0 = min(p[0] for poly in polys for p in poly), min(p[1] for poly in polys for p in poly)
    polys = [[[round(p[0] - x0, 3), round(p[1] - y0, 3)] for p in poly] for poly in polys]
    if any(geo.problem(poly) for poly in polys):
        notes["layout"].append(
            "Room outlines not used (they overlap or collapse after joining shared walls); rooms are stacked instead."
        )
        return None
    out = []
    for room, poly in zip(rooms, polys, strict=True):
        label = f"{room.get('number') or ''} {room['name']}".strip()
        rid = base = slug(label, f"room{len(out) + 1}")
        n = 2
        while rid in used_ids:
            rid, n = f"{base}-{n}", n + 1
        used_ids.add(rid)
        rect = geo.as_rect(poly)
        x, y, x1, y1 = bbox(poly)
        out.append(
            {
                **{k: v for k, v in room.items() if k != "polygon"},
                "id": rid,
                "name": label,
                "rect": rect or [x, y, round(x1 - x, 3), round(y1 - y, 3)],
                **({} if rect else {"polygon": poly}),
                "estimated": False,
                "area": round(area(poly), 2),
            }
        )
    notes["layout"].append(OUTLINES_USED + ": " + "; ".join(info) + ".")
    notes["layout"] += [
        f"Gap of {g['gap_m']} m between {g['rooms'][0]} and {g['rooms'][1]} left open." for g in gaps[:6]
    ]
    notes["layout"] += [f"{o['rooms'][0]} and {o['rooms'][1]} overlap by {o['area_m2']} m2." for o in overlaps[:6]]
    return out
