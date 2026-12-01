# backend/app/imaging/plan_check/spec_io.py
"""The building spec behind a model: a sidecar `<id>.spec` next to the model file, or a lossy rebuild from the model's parts."""

import json
import logging
import math
from typing import Any

from app.imaging.plan_check.shapes import read_shapes, storey_groups
from app.model3d.model import Model
from app.model3d.packs.building.geom import bbox, edges, rect_poly, seg_param
from app.model3d.store import ModelStore, norm_id

log = logging.getLogger("friday.imaging")


def _path(store: ModelStore, model_id: str):
    return store.root / f"{norm_id(model_id)}.spec"


def save_spec(store: ModelStore, model_id: str, spec: dict[str, Any], source_ids: list[str]) -> None:
    path = _path(store, model_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"spec": spec, "source_ids": source_ids[:8]}, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )


def _same_rooms(spec: dict[str, Any], model: Model) -> bool:
    """True when the spec's first storey has the model's rooms with the same bounding boxes (within 2 cm)."""
    boxes = {r["id"]: bbox([list(p) for p in r["polygon"]]) for r in read_shapes(model).rooms}
    mine = {}
    for r in spec["storeys"][0]["rooms"]:
        poly = r["polygon"] if "polygon" in r else rect_poly(*r["rect"])
        mine[r["id"]] = bbox(poly)
    return set(boxes) == set(mine) and all(
        max(abs(a - b) for a, b in zip(boxes[k], mine[k], strict=True)) < 0.02 for k in boxes
    )


def load_spec(store: ModelStore, model_id: str, model: Model) -> tuple[dict[str, Any], list[str]]:
    """(spec, remembered source ids): the stored spec while it still matches the model's rooms, else one rebuilt from the model."""
    path = _path(store, model_id)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        ids = [i for i in data.get("source_ids", []) if isinstance(i, str)]
        return (data["spec"] if _same_rooms(data["spec"], model) else rebuild_spec(model)), ids
    except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
        log.info("no usable stored spec for %s (%s); rebuilding from the model", model_id, type(e).__name__)
        return rebuild_spec(model), []


def _edge_opening(
    rooms: list[dict[str, Any]], a: tuple[float, float], b: tuple[float, float], kind: str, i: int
) -> dict[str, Any] | None:
    centre = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]
    width = math.dist(a, b)
    for r in rooms:
        for k, (p, q) in enumerate(edges(r["polygon"])):
            t, dist = seg_param(centre, p, q)
            length = math.dist(p, q)
            if dist <= 0.02 and 0 <= t <= 1 and length >= width:
                offset = max(0.0, min(t * length - width / 2, length - width))
                return {
                    "id": f"{r['id']}-{kind[0]}{i}",
                    "room": r["id"],
                    "edge": k,
                    "kind": kind,
                    "offset": round(offset, 3),
                    "width": round(width, 3),
                }
    return None


def rebuild_spec(model: Model) -> dict[str, Any]:
    """Ground-storey spec from the parts: rooms with polygons and colours, openings attached to room edges (furniture, roof detail are lost)."""
    groups = storey_groups(model)
    shapes = read_shapes(model)
    colors = {
        str(p.props.get("room")): p.color
        for p in model.parts.values()
        if p.props.get("kind") == "floor" and p.props.get("storey") == shapes.storey
    }
    rooms = [
        {
            "id": r["id"],
            "name": r["name"],
            "polygon": [list(p) for p in r["polygon"]],
            **({"floor_color": colors[r["id"]]} if colors.get(r["id"]) else {}),
        }
        for r in shapes.rooms
    ]
    openings = []
    for i, (a, b, kind) in enumerate(shapes.openings, 1):
        if (o := _edge_opening(rooms, a, b, kind, i)) is not None:
            openings.append(o)
    roof = {p.id: p for p in model.parts.values() if p.parent == "roof"}
    roof_spec = None
    if roof:
        first = next(p for pid, p in roof.items() if pid.startswith("roof-s"))
        roof_spec = {"type": "flat" if "roof-slab" in roof else "gable", "overhang": 0.4, "color": first.color}
    height = float(groups[0].props.get("height", 2.7))
    return {
        "name": "house",
        "units": "m",
        "storeys": [{"name": groups[0].name or "Ground", "height": height, "rooms": rooms, "openings": openings}],
        **({"roof": roof_spec} if roof_spec else {}),
    }


def fits(spec: dict[str, Any]) -> bool:
    from app.model3d.packs.building.build import building_from_spec
    from app.model3d.packs.building.spec import BuildingSpecError

    try:
        building_from_spec(spec)
    except BuildingSpecError:
        return False
    return True


def keep_fitting_openings(spec: dict[str, Any]) -> list[str]:
    """Drop, one by one, the openings the changed walls cannot take; returns their ids."""
    dropped: list[str] = []
    for st in spec["storeys"]:
        wanted, st["openings"] = st.get("openings") or [], []
        for o in wanted:
            st["openings"].append(o)
            if not fits(spec):
                st["openings"].pop()
                dropped.append(str(o.get("id")))
    return dropped
