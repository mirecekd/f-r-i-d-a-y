# backend/app/assets/web/commons.py
"""Wikimedia Commons adapter: File: pages of 3D files, licence and author from the extmetadata of the file."""

import json
import re
from typing import Any
from urllib.parse import urlencode

from app.assets.web import license as lic
from app.assets.web import ratelimit
from app.assets.web.http import Net, get, max_model_bytes
from app.assets.web.model import Hit
from app.assets.web.sources import Source
from app.webpages.urlguard import UrlRefused

API = "https://commons.wikimedia.org/w/api.php"
EXT_FORMATS = {"stl", "glb", "gltf", "obj", "ply"}
_TAG = re.compile(r"<[^>]+>")
_BASE = {"action": "query", "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": "320", "format": "json",
         "formatversion": "2", "iiextmetadatafilter": "LicenseShortName|License|LicenseUrl|Artist|ObjectName"}


def _text(html: object) -> str:
    return " ".join(_TAG.sub(" ", str(html or "")).replace("&amp;", "&").split())[:200]


def hit_of(page: dict[str, Any]) -> Hit | None:
    """A Hit for a File: page with an acceptable 3D file; None for anything else (no imageinfo, other type, unknown licence)."""
    title = str(page.get("title", ""))
    info = (page.get("imageinfo") or [{}])[0]
    ext = title.rpartition(".")[2].lower()
    if ext not in EXT_FORMATS or not info.get("url"):
        return None
    meta = info.get("extmetadata") or {}
    value = lambda k: (meta.get(k) or {}).get("value", "")  # noqa: E731
    spdx, nc = lic.normalize(value("License") or value("LicenseShortName"))
    if spdx is None:
        return None
    url = str(info["url"]).partition("?")[0]
    return Hit(
        source="commons", id=title, title=_text(value("ObjectName")) or title.removeprefix("File:").rpartition(".")[0],
        author=_text(value("Artist")) or "unknown", license=spdx, license_url=str(value("LicenseUrl")), nc=nc, formats=[ext],
        size_hint=info.get("size"), preview_url=str(info.get("thumburl", "")),
        page_url="https://commons.wikimedia.org/wiki/" + title.replace(" ", "_"), download_url=url)


def _pages(body: bytes) -> list[dict[str, Any]]:
    try:
        pages = json.loads(body)["query"]["pages"]
    except (ValueError, KeyError, TypeError):
        return []
    return [p for p in pages if isinstance(p, dict)]


async def search(source: Source, net: Net, query: str, limit: int) -> list[Hit]:
    """File search; the same query is answered from a 10-minute cache. Errors (also 429) propagate and are never cached."""
    key = f"search|{query}|{limit}"
    if (cached := ratelimit.cache_get(key)) is not None:
        return list(cached)
    params = {**_BASE, "generator": "search", "gsrnamespace": "6", "gsrsearch": f"{query} filetype:3d", "gsrlimit": str(min(max(limit * 3, 5), 30))}
    body = await get(f"{API}?{urlencode(params)}", source.hosts, net, max_bytes=2 * 1024 * 1024, total_s=8.0)
    hits = [h for p in _pages(body) if (h := hit_of(p))]
    ratelimit.cache_put(key, hits)
    return hits


async def category_files(source: Source, net: Net, category: str, limit: int = 500) -> list[Hit]:
    """3D files of `Category:<category>` (file namespace, no key needed), with the same metadata as a search; cached like a search."""
    key = f"category|{category}|{limit}"
    if (cached := ratelimit.cache_get(key)) is not None:
        return list(cached)
    params = {**_BASE, "generator": "categorymembers", "gcmtitle": f"Category:{category}", "gcmtype": "file", "gcmnamespace": "6",
              "gcmlimit": str(min(limit, 500))}
    body = await get(f"{API}?{urlencode(params)}", source.hosts, net, max_bytes=4 * 1024 * 1024, total_s=15.0)
    hits = [h for p in _pages(body) if (h := hit_of(p))]
    ratelimit.cache_put(key, hits)
    return hits


async def resolve(source: Source, net: Net, file_id: str) -> Hit:
    """A fresh look-up of one File: page; the download URL always comes from the catalog, never from the caller."""
    if not file_id.startswith("File:") or len(file_id) > 300:
        raise UrlRefused("not a Wikimedia Commons file id")
    body = await get(f"{API}?{urlencode({**_BASE, 'titles': file_id})}", source.hosts, net, max_bytes=2 * 1024 * 1024, total_s=15.0)
    for page in _pages(body):
        if (hit := hit_of(page)) and hit.id == file_id:
            return hit
    raise UrlRefused("that model is not on the catalog any more")


def size_ok(hit: Hit) -> bool:
    return hit.size_hint is None or hit.size_hint <= max_model_bytes()
