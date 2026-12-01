# backend/app/imaging/house_readings.py
"""Merge two readings of the same plan by room number: average the outlines they agree on, never drop a room only one found."""

import asyncio
import copy
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from app.imaging.plan_polygons import UNITS

log = logging.getLogger("friday.imaging")
AskJson = Callable[[str, list[dict[str, Any]], str, Callable[[str], dict[str, Any]]], Awaitable[dict[str, Any]]]
CENTROID_TOLERANCE = 0.08  # centroids closer than this share of the plan size count as the same place


def _area(poly: list[list[int]] | None) -> float:
    if not poly:
        return 0.0
    return abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(poly, poly[1:] + poly[:1], strict=True))) / 2


def _centroid(poly: list[list[int]]) -> tuple[float, float]:
    return sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)


def _key(r: dict[str, Any]) -> str:
    return str(r["number"]) if r.get("number") else "name:" + str(r["name"]).strip().lower()


def _label(r: dict[str, Any]) -> str:
    return f"{r['number']} {r['name']}" if r.get("number") else str(r["name"])


def _aligned(a: list[list[int]], b: list[list[int]]) -> list[list[int]]:
    """`b` with its start vertex turned to the one that lies closest to `a` (the two readings may start a ring at another corner)."""
    n = len(a)
    shifts = [b[k:] + b[:k] for k in range(n)]
    return min(shifts, key=lambda s: sum((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 for p, q in zip(a, s, strict=True)))


def _merge_room(a: dict[str, Any], b: dict[str, Any], span: float) -> tuple[dict[str, Any], str]:
    """(the room, how): vertex-wise mean when both outlines have the same vertex count and nearby centroids, else the larger one."""
    pa, pb = a.get("polygon"), b.get("polygon")
    if pa and pb and len(pa) == len(pb):
        (xa, ya), (xb, yb) = _centroid(pa), _centroid(pb)
        if ((xa - xb) ** 2 + (ya - yb) ** 2) ** 0.5 < CENTROID_TOLERANCE * span:
            pb = _aligned(pa, pb)
            return {**a, "polygon": [[round((p[0] + q[0]) / 2), round((p[1] + q[1]) / 2)] for p, q in zip(pa, pb, strict=True)]}, "averaged"
    return (a, "first") if _area(pa) >= _area(pb) else (b, "larger")


def _span(rooms: list[dict[str, Any]]) -> float:
    pts = [p for r in rooms for p in r.get("polygon") or []]
    if not pts:
        return UNITS
    return max(max(p[0] for p in pts) - min(p[0] for p in pts), max(p[1] for p in pts) - min(p[1] for p in pts), 1)


def merge_readings(first: dict[str, Any], second: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """(analysis, notes). Storeys are matched by level, rooms by number (else by name); scale data of `first` wins unless it is empty.
    A room found by one reading only is kept and noted as `single_reading`."""
    out = copy.deepcopy(first)
    notes: list[str] = []
    other = {st["level"]: st for st in second["storeys"]}
    for st in out["storeys"]:
        mate = other.get(st["level"])
        if mate is None:
            continue
        span = _span(st["rooms"] + mate["rooms"])
        by_key = {_key(r): r for r in mate["rooms"]}
        merged = []
        for r in st["rooms"]:
            m = by_key.pop(_key(r), None)
            if m is None:
                notes.append(f"Room {_label(r)}: single_reading (found by one of two readings of the plan; kept, check it)")
                merged.append(r)
            else:
                merged.append(_merge_room(r, m, span)[0])
        for r in by_key.values():
            notes.append(f"Room {_label(r)}: single_reading (found by one of two readings of the plan; kept, check it)")
            merged.append(r)
        st["rooms"] = merged
    for field in ("printed_dims", "printed_outer"):
        if not out.get(field) and second.get(field):
            out[field] = second[field]
    return out, notes


async def read_twice(
    ask_json: AskJson, system: str, parts: list[dict[str, Any]], model: str, parse: Callable[[str], dict[str, Any]]
) -> tuple[dict[str, Any], list[str]]:
    """(analysis, notes): the same reading asked twice in parallel and merged by room number (house_readings). A failing call
    falls back to the other one; when both fail the first error is raised."""
    first, second = await asyncio.gather(
        ask_json(system, parts, model, parse), ask_json(system, parts, model, parse), return_exceptions=True
    )
    if isinstance(first, BaseException) and isinstance(second, BaseException):
        raise first
    if isinstance(second, BaseException):
        log.warning("second plan reading failed: %s", type(second).__name__)
        return first, [f"The second reading of the plan failed ({type(second).__name__}); only one reading was used."]  # type: ignore[return-value]
    if isinstance(first, BaseException):
        log.warning("first plan reading failed: %s", type(first).__name__)
        return second, [f"The first reading of the plan failed ({type(first).__name__}); only one reading was used."]
    return merge_readings(first, second)
