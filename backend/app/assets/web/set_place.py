# backend/app/assets/web/set_place.py
"""web_model_place_set: import all parts of a set and place them under one group with the SAME unit and origin."""

import asyncio
import hashlib
from typing import TYPE_CHECKING, Any

from app.assets.web import store
from app.assets.web.meshbox import MeshBox, read_box
from app.assets.web.set_anchors import anchors_of, box_json
from app.assets.web.set_extras import build_extra, extra_corners, parse_extras
from app.assets.web.sets_frame import shared_frame, union_box
from app.assets.web.sets_logic import MAX_TERMS, frame_of, overall_side, side_of
from app.scene import SceneError
from app.webpages.urlguard import UrlRefused

if TYPE_CHECKING:
    from app.assets.web.tools import WebModels

MAX_FIT_TOTAL = 100.0
IMPORT_PARALLEL = 2
MESH_FORMATS = ("stl", "obj", "ply")


def _num(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e9


async def _import_all(web: "WebModels", handles: list[str]) -> list[tuple[str, dict[str, Any], bool]]:
    gate = asyncio.Semaphore(IMPORT_PARALLEL)

    async def one(ref: str) -> tuple[str, dict[str, Any], bool]:
        async with gate:
            return await web._ensure(ref)

    return list(await asyncio.gather(*(one(h) for h in handles)))


def _box_of(asset_id: str, meta: dict[str, Any]) -> MeshBox:
    if meta["format"] not in MESH_FORMATS:
        raise UrlRefused(f"{meta['title']} is a {meta['format']} file; sets can only combine stl, obj and ply meshes")
    body = store.model_path(asset_id, meta["format"]).read_bytes()
    try:
        return read_box(body, meta["format"])
    except UrlRefused as e:
        raise UrlRefused(f"{meta['title']}: {e}") from e


async def import_boxes(web: "WebModels", handles: list[str]) -> tuple[list[tuple[str, dict[str, Any], bool]], list[MeshBox]]:
    """Import (or reuse) every handle and read its real bounding box."""
    imported = await _import_all(web, list(dict.fromkeys(handles)))
    boxes = await asyncio.gather(*(asyncio.to_thread(_box_of, aid, meta) for aid, meta, _ in imported))
    return imported, list(boxes)


async def place_set(web: "WebModels", a: dict[str, Any]) -> dict[str, Any]:
    handles, pos, fit_total = a.get("handles"), a.get("pos"), a.get("fit_total", 6.0)
    prefix, color = a.get("label_prefix"), a.get("color")
    try:
        extras = parse_extras(a.get("extras"))
    except ValueError as e:
        return {"error": str(e)}
    mirror, dry_run = a.get("mirror"), a.get("dry_run") is True
    if mirror not in (None, "x"):
        return {"error": "mirror must be 'x' (left-right) or absent"}
    if not (isinstance(handles, list) and 0 < len(handles) <= MAX_TERMS and all(isinstance(h, str) and h for h in handles)):
        return {"error": f"handles must be 1 to {MAX_TERMS} handles from web_model_set (or asset_ids of earlier placements)"}
    if pos is not None and not (isinstance(pos, list) and len(pos) == 3 and all(_num(x) for x in pos)):
        return {"error": "pos must be [x, y, z] numbers"}
    if not _num(fit_total) or not 0 < float(fit_total) <= MAX_FIT_TOTAL:
        return {"error": f"fit_total must be a number above 0 and at most {MAX_FIT_TOTAL:g}"}
    if any(v is not None and not isinstance(v, str) for v in (prefix, color)):
        return {"error": "label_prefix and color must be strings"}
    try:
        imported, boxes = await import_boxes(web, handles)
        corners = [MeshBox(*extra_corners(e), 0) for e in extras]
        unit, origin = shared_frame([*boxes, *corners], float(fit_total))
    except UrlRefused as e:
        return {"error": f"cannot place the set: {e}"}
    if dry_run:
        return _measure(imported, boxes, corners, unit, origin)
    group_id = _group_id(web, [aid for aid, _, _ in imported])
    group = {"id": group_id, "kind": "group", "label": ((prefix or "Set") + "")[:200], "pos": [float(x) for x in pos] if pos else [0.0, 0.0, 0.0]}
    if mirror:
        group["scale"] = [-1, 1, 1]  # a mirrored group: three.js flips the face winding for a negative determinant and normals stay correct
    ops: list[dict[str, Any]] = [{"op": "add", "obj": group}]
    parts: list[dict[str, Any]] = []
    for (aid, meta, _), box in zip(imported, boxes, strict=True):
        ext = meta["format"]
        obj: dict[str, Any] = {"id": web._object_id(aid), "kind": "mesh", "url": f"/asset-models/{aid}.{ext}", "format": ext, "parent": group_id,
                               "unit": unit, "origin": list(origin), "up": "y" if ext == "obj" else "z", "label": ((prefix + " ") if prefix else "")[:60]
                               + meta["title"][:140]}
        if color:
            obj["color"] = color
        ops.append({"op": "add", "obj": obj})
        parts.append({"title": meta["title"], "license": meta["license"], "bytes": meta.get("bytes"), "triangles": box.triangles,
                      "object_id": obj["id"], "side": side_of(meta["title"]), "bbox": box_json(box), "anchors": anchors_of(box)})
    up = "y" if all(m["format"] == "obj" for _, m, _ in imported) else "z"
    for e in extras:
        ops += [{"op": "add", "obj": o} for o in build_extra(e, group_id, unit, origin, color, up)]
    try:
        web.ctx.scene.apply(ops)
    except SceneError as e:
        return {"error": str(e)}
    await web.ctx.emit({"t": "scene", "ops": ops})
    for aid, meta, _ in imported:
        web.placed[aid] = meta
    await web.ctx.emit({"t": "assets", "items": web.credits()})
    same = len({frame_of(m["title"], m["author"]) for _, m, _ in imported}) == 1
    out: dict[str, Any] = {"ok": True, "group_id": group_id, "parts": parts, "unit": unit, "origin": list(origin),
                           "side": overall_side([p["side"] for p in parts]), "same_frame": same,
                           "credits": [m for m in web.credit_lines()], "union_box": box_json(union_box([*boxes, *corners]))}
    if mirror:
        out["mirrored"] = "x"
        out["note_mirror"] = "the set is a mirror image of the scans (left-right swapped); say so to the user"
    if extras:
        out["extras"] = [{"id": e.id, "object_id": f"{group_id}:{e.id}", "shape": e.shape, "label": e.label} for e in extras]
        out["note"] = "extras are procedural approximations, not scans; tell the user and offer a better scan if they need accuracy"
    if not same:
        out["warning"] = "the parts do not come from one collection, so they may not line up"
    return out


def _measure(imported: list[tuple[str, dict[str, Any], bool]], boxes: list[MeshBox], corners: list[MeshBox], unit: float,
             origin: tuple[float, float, float]) -> dict[str, Any]:
    """dry_run: bbox, anchors and the union box of every part in source units; nothing is placed and no credit is recorded."""
    parts = [{"title": m["title"], "side": side_of(m["title"]), "bbox": box_json(b), "anchors": anchors_of(b)}
             for (_, m, _), b in zip(imported, boxes, strict=True)]
    return {"ok": True, "dry_run": True, "parts": parts, "union_box": box_json(union_box([*boxes, *corners])), "unit": unit, "origin": list(origin),
            "hint": "nothing was placed; choose extras between the anchors (end_a, end_b in source units) and call again without dry_run"}


def _group_id(web: "WebModels", asset_ids: list[str]) -> str:
    digest = hashlib.sha256("|".join(sorted(asset_ids)).encode()).hexdigest()[:8]
    taken = {o["id"] for o in web.ctx.scene.objects()}
    n = 0
    while (gid := f"set:{digest}" + (f"-{n}" if n else "")) in taken:
        n += 1
    return gid
