# backend/app/model3d/packs/building/furnish_place.py
"""Placement strategies: wall, run, beside, in_front, around and centre. Each returns a Placed item or None; nothing is added to the layout."""

import math
from typing import Any

from app.model3d.packs.building.furnish_geom import WALL_GAP, Edge, box, facing, quad_fits, rot_for
from app.model3d.packs.building.furnish_layout import Layout, Placed

STEP = 0.05
CHAIR_GAP = 0.05


def sizes(rule: dict[str, Any]) -> list[list[float]]:
    return [rule["size"], *rule.get("alt_sizes", [])]


def norm(deg: float) -> float:
    return (deg + 180.0) % 360.0 - 180.0


def sorted_edges(lay: Layout) -> list[Edge]:
    return sorted(lay.room.edges, key=lambda e: -e.length)


def on_edge(lay: Layout, rule: dict[str, Any], size: list[float], e: Edge, s: float) -> Placed | None:
    """Item with its back to wall edge `e`, its left side `s` metres from the edge start."""
    w, d, _ = size
    k, off = s + w / 2, e.half_t + WALL_GAP + d / 2
    centre = [e.a[0] + e.u[0] * k + e.n[0] * off, e.a[1] + e.u[1] * k + e.n[1] * off]
    rot = rot_for(e.n)
    if rule.get("avoid_door_facing") and any(o.n[0] * e.n[0] + o.n[1] * e.n[1] < -0.7 for o in lay.room.doors()):
        return None
    return lay.make(rule, size, centre, rot, e, s)


def offsets(span: float, align: str) -> list[float]:
    if span < 0:
        return []
    steps = [i * STEP for i in range(int(span / STEP) + 1)] + [span]
    return sorted(steps, key=lambda s: abs(s - span / 2)) if align == "centre" else steps


def along_wall(lay: Layout, rule: dict[str, Any], edges: list[Edge]) -> Placed | None:
    for size in sizes(rule):
        for e in edges:
            for s in offsets(e.length - size[0], rule.get("align", "start")):
                if (p := on_edge(lay, rule, size, e, s)):
                    return p
    return None


def wall(lay: Layout, rule: dict[str, Any], by_name: dict[str, Placed]) -> Placed | None:
    edges = sorted_edges(lay)
    if (anchor := by_name.get(rule.get("opposite_of", ""))) and anchor.edge:
        facing_edges = [e for e in edges if e.n[0] * anchor.edge.n[0] + e.n[1] * anchor.edge.n[1] < -0.9]
        if (p := along_wall(lay, rule, facing_edges)):
            return p
    return along_wall(lay, rule, edges)


def run_on_edge(lay: Layout, rules: list[dict[str, Any]], e: Edge) -> list[Placed | None]:
    """Place the rules one after another along `e`; the items stay in the layout (the caller trims it)."""
    cursor, out = 0.0, []
    for rule in rules:
        found = None
        for size in sizes(rule):
            for s in offsets(e.length - size[0], "start"):
                if s >= cursor - 1e-9 and (found := on_edge(lay, rule, size, e, s)):
                    break
            if found:
                break
        if found:
            lay.items.append(found)
            cursor = found.s + found.size[0]
        out.append(found)
    return out


def run(lay: Layout, rules: list[dict[str, Any]]) -> list[Placed | None]:
    """The run on the edge that takes most items (longest wall wins a tie); items are added to the layout."""
    base = len(lay.items)
    best: tuple[int, Edge] | None = None
    for e in sorted_edges(lay):
        count = sum(p is not None for p in run_on_edge(lay, rules, e))
        del lay.items[base:]
        if best is None or count > best[0]:
            best = (count, e)
    return run_on_edge(lay, rules, best[1]) if best else [None] * len(rules)


def beside(lay: Layout, rule: dict[str, Any], anchor: Placed, k: int) -> Placed | None:
    if anchor.edge is None:
        return None
    for size in sizes(rule):
        s = anchor.s + anchor.size[0] + WALL_GAP if k % 2 == 0 else anchor.s - size[0] - WALL_GAP
        if (p := on_edge(lay, rule, size, anchor.edge, s)):
            return p
    return None


def in_front(lay: Layout, rule: dict[str, Any], anchor: Placed) -> Placed | None:
    for size in sizes(rule):
        f = facing(anchor.rot)
        off = anchor.size[1] / 2 + rule.get("gap", 0.0) + size[1] / 2
        centre = [anchor.centre[0] + f[0] * off, anchor.centre[1] + f[1] * off]
        if (p := lay.make(rule, size, centre, norm(anchor.rot + rule.get("turn", 0.0)))):
            return p
    return None


def around(lay: Layout, rule: dict[str, Any], anchor: Placed, k: int) -> Placed | None:
    """Chair slot k (long sides first) around the anchor, facing its centre."""
    aw, ad, _ = anchor.size
    cw, cd, _ = rule["size"]
    ex = [math.cos(math.radians(anchor.rot)), math.sin(math.radians(anchor.rot))]
    ez = facing(anchor.rot)
    ox, oz = [(0.0, 1.0), (0.0, -1.0), (1.0, 0.0), (-1.0, 0.0)][k % 4]
    dist = (ad / 2 + cd / 2 if oz else aw / 2 + cd / 2) + CHAIR_GAP
    d = [ex[0] * ox * dist + ez[0] * oz * dist, ex[1] * ox * dist + ez[1] * oz * dist]
    centre = [anchor.centre[0] + d[0], anchor.centre[1] + d[1]]
    return lay.make(rule, rule["size"], centre, rot_for([-d[0] / dist, -d[1] / dist]))


def centre(lay: Layout, rule: dict[str, Any]) -> Placed | None:
    """Item near the room centre with `pad` metres of free floor around it (room for chairs)."""
    w, d, _ = rule["size"]
    pad = rule.get("pad", 0.0)
    c0 = lay.room.centroid
    xs, ys = [p[0] for p in lay.room.poly], [p[1] for p in lay.room.poly]
    rots = [0.0, 90.0] if max(xs) - min(xs) >= max(ys) - min(ys) else [90.0, 0.0]
    grid = sorted(((i * 0.1, j * 0.1) for i in range(-10, 11) for j in range(-10, 11)), key=lambda t: (t[0] ** 2 + t[1] ** 2, t))
    for rot in rots:
        for dx, dy in grid:
            c = [c0[0] + dx, c0[1] + dy]
            ring = box(c, w + 2 * pad, d + 2 * pad, rot)
            if quad_fits(ring, lay.room) and lay.free(ring) and (p := lay.make(rule, rule["size"], c, rot)):
                return p
    return None
