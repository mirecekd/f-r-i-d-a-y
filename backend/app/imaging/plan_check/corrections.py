# backend/app/imaging/plan_check/corrections.py
"""Apply the compare result to a building spec: polygon edits by room id and one uniform scale factor; invalid edits are dropped."""

import copy
import statistics
from typing import Any

from app.imaging.plan_check.spec_io import fits
from app.model3d.packs.building.geom import area, bbox
from app.model3d.packs.building.scale import building_scale_to_room
from app.model3d.packs.building.spec import BuildingSpecError

SCALE_TOLERANCE = 0.08
SCALE_RANGE = (0.4, 2.5)
MAX_MOVE_M = 30.0
AREA_M2 = (0.5, 400.0)


def _room(spec: dict[str, Any], rid: str) -> dict[str, Any] | None:
    return next((r for st in spec["storeys"][:1] for r in st["rooms"] if r["id"] == rid), None)


def _poly(room: dict[str, Any]) -> list[list[float]]:
    if "polygon" in room:
        return room["polygon"]
    x, y, w, d = room["rect"]
    return [[x, y], [x + w, y], [x + w, y + d], [x, y + d]]


def _set_polygon(room: dict[str, Any], poly: list[list[float]]) -> None:
    room.pop("rect", None)
    room["polygon"] = [[round(p[0], 3), round(p[1], 3)] for p in poly]


def apply_defects(spec: dict[str, Any], defects: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, str]], list[str]]:
    """(new spec, applied [{room, what}], dropped [reason]). Only edits that keep the spec buildable survive."""
    out = copy.deepcopy(spec)
    applied: list[dict[str, str]] = []
    dropped: list[str] = []
    for d in defects:
        rid, fix = d["room_id"], d["fix"]
        room = _room(out, rid)
        if room is None:
            dropped.append(f"{rid}: not a room of the ground storey")
            continue
        old = copy.deepcopy(room)
        if fix["polygon"]:
            if not AREA_M2[0] <= area(fix["polygon"]) <= AREA_M2[1]:
                dropped.append(f"{rid}: corrected polygon has an implausible area")
                continue
            _set_polygon(room, fix["polygon"])
            what = f"{d['kind']}: polygon replaced ({len(fix['polygon'])} corners)"
        elif fix["move"] and max(abs(fix["move"][0]), abs(fix["move"][1])) <= MAX_MOVE_M:
            dx, dy = fix["move"]
            _set_polygon(room, [[p[0] + dx, p[1] + dy] for p in _poly(room)])
            what = f"{d['kind']}: moved by {dx:+.2f}, {dy:+.2f} m"
        else:
            dropped.append(f"{rid}: {d['kind']} has no usable numeric correction")
            continue
        if fits(out):
            applied.append({"room": rid, "what": what})
        else:
            room.clear()
            room.update(old)
            dropped.append(f"{rid}: the edit made the spec invalid")
    return out, applied, dropped


def scale_factor(spec: dict[str, Any], dims: list[dict[str, Any]]) -> float | None:
    """Median ratio printed / modelled extent over the read dimensions, or None when within 8 percent of 1."""
    ratios = []
    for d in dims:
        rooms = [r for rid in d["room_ids"] if (r := _room(spec, rid))]
        if not rooms:
            continue
        i = 0 if d["axis"] == "x" else 1
        boxes = [bbox(_poly(r)) for r in rooms]
        extent = max(b[i + 2] for b in boxes) - min(b[i] for b in boxes)
        if extent >= 0.5:
            ratios.append(d["value_m"] / extent)
    if not ratios:
        return None
    k = statistics.median(ratios)
    return k if abs(k - 1) > SCALE_TOLERANCE and SCALE_RANGE[0] <= k <= SCALE_RANGE[1] else None


def apply_scale(spec: dict[str, Any], dims: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, str] | None]:
    """The spec scaled uniformly by `scale_factor`, with the applied note; the spec unchanged when no scale is needed or it breaks."""
    k = scale_factor(spec, dims)
    first = _room(spec, dims[0]["room_ids"][0]) if k and dims else None
    if k is None or first is None:
        return spec, None
    x0, _, x1, _ = bbox(_poly(first))
    try:
        scaled = building_scale_to_room(spec, dims[0]["room_ids"][0], (x1 - x0) * k)
    except BuildingSpecError:
        return spec, None
    return (scaled, {"room": "*", "what": f"scale: whole plan x{k:.2f} from the printed dimensions"}) if fits(scaled) else (spec, None)
