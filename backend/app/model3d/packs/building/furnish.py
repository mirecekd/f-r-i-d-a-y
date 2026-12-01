# backend/app/model3d/packs/building/furnish.py
"""Automatic furnishing: a programme per room type is placed by rule and returned in the existing spec `furniture` format."""

import copy
from dataclasses import dataclass, field
from typing import Any

from app.model3d.packs.building import furnish_place as fp
from app.model3d.packs.building.furnish_ctx import room_contexts
from app.model3d.packs.building.furnish_layout import Layout, Placed
from app.model3d.packs.building.furnish_rules import PROGRAMMES, room_type
from app.model3d.packs.building.spec import normalize


@dataclass
class Furnished:
    items: list[dict[str, Any]] = field(default_factory=list)
    skipped: list[dict[str, str]] = field(default_factory=list)
    per_room: dict[str, int] = field(default_factory=dict)


def spec_item(room_id: str, p: Placed) -> dict[str, Any]:
    name = p.rule["item"]
    return {"room": room_id, "kind": p.rule["kind"], "name": name, "pos": [round(p.centre[0], 3), round(p.centre[1], 3)],
            "rot": round(p.rot, 1), "size": [round(v, 3) for v in p.size], "color": p.rule["color"]}


def place_rule(lay: Layout, rule: dict[str, Any], by_name: dict[str, list[Placed]], k: int) -> Placed | None:
    kind = rule["place"]
    anchors = by_name.get(rule.get("anchor") or rule.get("opposite_of") or "", [])
    if kind == "wall":
        return fp.wall(lay, rule, {n: v[0] for n, v in by_name.items()})
    if kind == "centre":
        return fp.centre(lay, rule)
    if not anchors:
        return None
    if kind == "beside":
        return fp.beside(lay, rule, anchors[0], k)
    if kind == "in_front":
        return fp.in_front(lay, rule, anchors[0])
    return fp.around(lay, rule, anchors[0], k)


def furnish_room(room: Any, kind: str) -> tuple[list[Placed], list[dict[str, str]]]:
    lay, by_name, skipped = Layout(room), {}, []
    rules = PROGRAMMES[kind]
    i = 0
    while i < len(rules):
        rule = rules[i]
        if rule.get("min_area", 0) > room.area or rule.get("unless") in by_name:
            i += 1
            continue
        if rule["place"] == "run":
            j = i
            while j < len(rules) and rules[j]["place"] == "run":
                j += 1
            group = rules[i:j]
            results = fp.run(lay, group)
            i = j
        else:
            group = [rule] * rule.get("repeat", 1)
            results = []
            for k in range(len(group)):
                p = place_rule(lay, rule, by_name, k)
                if p:
                    lay.items.append(p)
                results.append(p)
            i += 1
        for r, p in zip(group, results, strict=True):
            if p:
                by_name.setdefault(r["item"], []).append(p)
            else:
                skipped.append({"room": room.id, "item": r["item"], "reason": "does not fit"})
    return lay.items, skipped


def furnish_storey(storey: dict[str, Any], rooms: list[str] | None = None, replace: bool = False) -> Furnished:
    """Furniture for the rooms of one normalised storey. Rooms that already have furniture are left alone unless `replace`;
    `rooms` limits the work to those ids or names. Returns the NEW items only (the caller merges them)."""
    out = Furnished()
    have = {f.get("room") for f in storey["furniture"]}
    wanted = {str(r).lower() for r in rooms or []}
    for room in room_contexts(storey):
        if wanted and room.id.lower() not in wanted and room.name.lower() not in wanted:
            continue
        kind = room_type(room.name, room.id)
        if kind is None or (room.id in have and not replace):
            continue
        placed, skipped = furnish_room(room, kind)
        out.items += [spec_item(room.id, p) for p in placed]
        out.skipped += skipped
        out.per_room[room.id] = len(placed)
    return out


def furnish_spec(spec: dict[str, Any], rooms: list[str] | None = None, replace: bool = False) -> tuple[dict[str, Any], Furnished]:
    """A furnished COPY of the building spec (all storeys) and the totals; with `replace` the old items of the touched rooms go."""
    new = normalize(spec)
    total = Furnished()
    for st in new["storeys"]:
        res = furnish_storey(st, rooms, replace)
        if replace:
            st["furniture"] = [f for f in st["furniture"] if f.get("room") not in res.per_room]
        st["furniture"] += copy.deepcopy(res.items)
        total.items += res.items
        total.skipped += res.skipped
        total.per_room.update(res.per_room)
    return new, total
