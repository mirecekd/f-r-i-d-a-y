# backend/app/assets/web/import_.py
"""import_model: download one catalog model through the guarded fetcher, verify it by content and store it with its credit sidecar."""

import asyncio
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.assets.web import commons, magic, store, zipread
from app.assets.web import license as lic
from app.assets.web.http import Net, get, max_model_bytes
from app.assets.web.search import ADAPTERS, source_of
from app.webpages.urlguard import UrlRefused

DOWNLOAD_S = 60.0
ZIP_MAGIC = b"PK\x03\x04"


@dataclass(frozen=True)
class Imported:
    asset_id: str
    ext: str
    meta: dict[str, Any]
    downloaded: bool


def _existing(asset_id: str) -> Imported | None:
    meta = store.read_meta(asset_id)
    return Imported(asset_id, meta["format"], meta, False) if meta else None


def _verified(body: bytes, claimed: str, limit: int) -> tuple[bytes, str]:
    """(model bytes, extension) after unpacking a single-model zip and checking the content against the format."""
    if body.startswith(ZIP_MAGIC):
        body, claimed = zipread.single_model(body, limit)
    check = magic.CHECKS.get(claimed)
    if check is None or not check(body):
        raise UrlRefused(f"the file is not a valid {claimed or 'unknown'} model")
    return body, claimed


async def import_model(handle: str, *, net: Net | None = None) -> Imported:
    """Import the catalog item named by `handle` (`<source>:<id>` from search_web). Idempotent. Raises UrlRefused with a user-fit message."""
    net = net or Net()
    found = source_of(handle)
    if found is None:
        raise UrlRefused("unknown or disabled catalog item; search again with web_model_search")
    source, item_id = found
    asset_id = store.web_id(handle)
    if done := _existing(asset_id):
        return done
    hit = await ADAPTERS[source.adapter or ""].resolve(source, net, item_id)  # fresh look-up: URL and licence come from the catalog
    if not lic.permitted(hit.license, hit.nc, source.license_policy):
        raise UrlRefused(f"the licence {hit.license} is not allowed")
    limit = max_model_bytes()
    if not commons.size_ok(hit):
        raise UrlRefused(f"the model is larger than {limit // (1024 * 1024)} MB")
    raw = await get(hit.download_url, source.hosts, net, max_bytes=limit, total_s=DOWNLOAD_S)
    body, ext = _verified(raw, hit.formats[0], limit)
    meta = {"title": hit.title, "author": hit.author, "license": hit.license, "license_url": hit.license_url, "source": source.id,
            "source_id": item_id, "page_url": hit.page_url, "format": ext, "imported_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "bytes": len(body)}
    await asyncio.to_thread(_write, asset_id, ext, body, meta)
    return Imported(asset_id, ext, meta, True)


def _write(asset_id: str, ext: str, body: bytes, meta: dict[str, Any]) -> None:
    store.write_atomic(store.model_path(asset_id, ext), body)
    store.write_atomic(store.web_dir() / f"{asset_id}.json", json.dumps(meta, indent=1).encode("utf-8"))
