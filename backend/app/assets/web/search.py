# backend/app/assets/web/search.py
"""search_web: query the enabled web catalogs concurrently, drop what the licence policy forbids, rank, return plain dicts."""

import asyncio
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from app.assets.web import commons
from app.assets.web import license as lic
from app.assets.web.http import Net
from app.assets.web.model import FORMAT_RANK, Hit
from app.assets.web.sources import Source, active_sources, load_sources
from app.webpages.urlguard import UrlRefused

log = logging.getLogger("friday.assets.web")
ADAPTERS = {"commons": commons}
TIMEOUT_S = 8.0
MAX_LIMIT = 8


@dataclass
class WebSearch:
    hits: list[Hit] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # sources that failed, timed out or are rate limited
    skipped_reasons: dict[str, str] = field(default_factory=dict)  # source id -> short reason for the user

    def skip(self, source_id: str, error: BaseException) -> None:
        self.skipped.append(source_id)
        self.skipped_reasons[source_id] = reason_of(error)


def reason_of(error: BaseException) -> str:
    """A short reason fit for the user; only our own UrlRefused messages are shown, anything else is a generic failure."""
    if isinstance(error, UrlRefused):
        return str(error)[:160]
    return "timed out" if isinstance(error, TimeoutError) else "failed"


def _words(text: str) -> set[str]:
    return {w for w in re.split(r"[^a-z0-9]+", text.lower()) if w}


def _rank(hit: Hit, words: set[str]) -> tuple[float, int, int]:
    title = _words(hit.title) | _words(hit.id)
    overlap = len(words & title) / len(words) if words else 0.0
    return (-overlap, min((FORMAT_RANK.get(f, 9) for f in hit.formats), default=9), len(hit.title))


async def _one(source: Source, net: Net, query: str, limit: int) -> list[Hit]:
    adapter = ADAPTERS[source.adapter or ""]
    async with asyncio.timeout(TIMEOUT_S):
        return await adapter.search(source, net, query, limit)


async def search_web(query: str, sources: list[str] | None = None, limit: int = MAX_LIMIT, *, net: Net | None = None) -> WebSearch:
    net = net or Net()
    limit = max(1, min(int(limit), MAX_LIMIT))
    chosen = [s for s in active_sources(sources) if s.adapter in ADAPTERS]
    results = await asyncio.gather(*(_one(s, net, query, limit) for s in chosen), return_exceptions=True)
    out = WebSearch()
    words = _words(query)
    for source, res in zip(chosen, results, strict=True):
        if isinstance(res, BaseException):
            log.warning("web catalog %s failed: %s", source.id, type(res).__name__)
            out.skip(source.id, res)
            continue
        out.hits += [h for h in res if lic.permitted(h.license, h.nc, source.license_policy) and commons.size_ok(h)]
    out.hits.sort(key=lambda h: _rank(h, words))
    out.hits = out.hits[:limit]
    return out


def public(result: WebSearch) -> dict[str, Any]:
    out: dict[str, Any] = {"ok": True, "results": [h.public() for h in result.hits]}
    if result.skipped:
        out["skipped_sources"] = result.skipped
        out["skipped_reasons"] = result.skipped_reasons
    if not result.hits:
        out["hint"] = "nothing found; try another English synonym (e.g. humerus, upper arm bone)"
    return out


def source_of(handle: object) -> tuple[Source, str] | None:
    """Split a handle `<source>:<id>` into its enabled source and the id; None for anything else."""
    if not isinstance(handle, str) or ":" not in handle or len(handle) > 400:
        return None
    sid, _, hid = handle.partition(":")
    source = load_sources().get(sid)
    return (source, hid) if source and source.active() and source.adapter in ADAPTERS and hid else None
