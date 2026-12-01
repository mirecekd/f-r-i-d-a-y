# backend/app/assets/web/sets.py
"""Part-set search on Wikimedia Commons: every English term is searched in several forms plus the part categories, one consistent set is picked."""

import asyncio
import logging
from typing import Any

from app.assets.web import commons
from app.assets.web import license as lic
from app.assets.web.http import Net
from app.assets.web.model import Hit
from app.assets.web.search import reason_of
from app.assets.web.set_anchors import gaps_of, mirror_hint
from app.assets.web.sets_logic import (
    BODYPARTS,
    CATEGORIES,
    MAX_TERMS,
    SIDES,
    TermPick,
    choose,
    frame_key,
    overall_side,
    variants,
)
from app.assets.web.sources import Source, load_sources

log = logging.getLogger("friday.assets.web")
TERM_TIMEOUT_S = 25.0


def _permitted(hits: list[Hit], source: Source) -> list[Hit]:
    return [h for h in hits if lic.permitted(h.license, h.nc, source.license_policy) and commons.size_ok(h)]


async def _pool_of(source: Source, net: Net, term: str, limit: int) -> list[Hit]:
    """Hits for one term from its query variants (sequential: the rate limiter paces them), deduplicated by handle."""
    seen: dict[str, Hit] = {}
    async with asyncio.timeout(TERM_TIMEOUT_S):
        for query in variants(term):
            for hit in await commons.search(source, net, query, limit):
                seen.setdefault(hit.id, hit)
    return _permitted(list(seen.values()), source)


async def _category_pool(source: Source, net: Net, skipped: dict[str, str]) -> list[Hit]:
    out: list[Hit] = []
    for name in CATEGORIES:
        try:
            out += await commons.category_files(source, net, name)
        except Exception as e:  # noqa: BLE001 - a missing category must not fail the set
            log.warning("web category %s failed: %s", name, type(e).__name__)
            skipped[f"category:{name}"] = reason_of(e)
    return _permitted(out, source)


def _public_pick(p: TermPick) -> dict[str, Any]:
    if p.hit is None:
        return {"term": p.term, "found": False}
    out = {"term": p.term, "found": True, "side": p.side, "alternatives": p.alternatives, **p.hit.public()}
    return out


def _out_of_frame(picks: list[TermPick]) -> list[str]:
    """Terms whose best hit comes from another frame than the one shared by at least two other picks: their scans would not line up, so they are gaps."""
    keys = [frame_key(p.hit) for p in picks if p.hit]
    if len(keys) < 3:
        return []
    top = max(set(keys), key=lambda k: (keys.count(k), k == BODYPARTS))
    if keys.count(top) < 2:
        return []
    return [p.term for p in picks if p.hit and frame_key(p.hit) != top]


async def find_set(terms: list[str], collection: str | None = None, limit_per_term: int = 2, side: str = "right", *, net: Net | None = None) -> dict[str, Any]:
    """Best hit per term from ONE consistent collection. Never raises for catalog trouble: it is reported in `skipped_sources`."""
    net = net or Net()
    source = load_sources()["commons"]
    limit = max(1, min(int(limit_per_term), 5))
    terms = list(dict.fromkeys(t.strip() for t in terms if t.strip()))[:MAX_TERMS]
    skipped: dict[str, str] = {}
    pools: dict[str, list[Hit]] = {}
    category = await _category_pool(source, net, skipped)
    for term in terms:
        try:
            pools[term] = await _pool_of(source, net, term, limit)
        except Exception as e:  # noqa: BLE001 - rate limits and timeouts become a note
            log.warning("web set term %s failed: %s", term, type(e).__name__)
            skipped[f"term:{term}"] = reason_of(e)
            pools[term] = []
        pools[term] += category
    side = side if side in SIDES else "right"
    picks, same_frame = choose(terms, pools, collection, side)
    out: dict[str, Any] = {"ok": True, "wanted_side": side, "parts": [_public_pick(p) for p in picks], "same_frame": same_frame and all(p.hit for p in picks),
                           "side": overall_side([p.side for p in picks if p.hit])}
    stray = _out_of_frame(picks)
    found = [p.hit.handle for p in picks if p.hit and p.term not in stray]
    out["handles"] = found
    for part in out["parts"]:
        if part["term"] in stray:
            part["in_frame"] = False
    if stray:
        out["out_of_frame"] = stray
    if skipped:
        out["skipped_sources"] = skipped
    missing = [p.term for p in picks if not p.hit]
    if missing:
        out["missing"] = missing
        out["hint"] = "no model for: " + ", ".join(missing) + "; offer the parts that exist or a single related part"
    if missing or stray:
        out["gaps"] = gaps_of([*missing, *stray], [p.term for p in picks if p.hit and p.term not in stray])
    if mirror := mirror_hint(side, [(p.term, p.side) for p in picks if p.hit]):
        out["mirror"] = mirror
    if not out["same_frame"] and len(found) > 1 and not stray:
        out["warning"] = "the parts come from different collections and may not share one coordinate frame; place them one by one"
    return out
