# backend/app/files/ops/stored.py
"""Store a file the model produced like an upload (same folder, ids, deck row) and describe it for the tool result."""

import re
import unicodedata
from typing import Any

from app.deck.items import item_id
from app.files import store
from app.files.common import ExtractError
from app.files.extract import extract
from app.vision import store as image_store
from app.vision.images import MAX_BYTES as IMAGE_MAX
from app.vision.images import inspect_image

MAX_OUTPUT = 10 * 1024 * 1024
_JUNK = re.compile(r"[^A-Za-z0-9._-]+")


class OpsError(ValueError):
    """The operation cannot be done; the message is safe to hand to the model."""


def clean_name(title: object, ext: str) -> str:
    """ASCII letters, digits, dash, underscore and dot only; always ends in `.ext`; never a path."""
    plain = unicodedata.normalize("NFKD", str(title or "")).encode("ascii", "ignore").decode()
    stem = re.sub(r"\.{2,}", ".", _JUNK.sub("_", plain)).strip("._-")
    stem = re.sub(r"\.(?:%s)$" % re.escape(ext), "", stem, flags=re.I).strip("._-")
    return f"{(stem or 'file')[:80]}.{ext}"


def parent_deck_id(ref: dict[str, Any] | None) -> str | None:
    """Deck id of a stored file or image meta (None when there is no parent)."""
    if not ref:
        return None
    return item_id("image" if "ext" in ref else "file", ref["id"])


def store_file(data: bytes, title: object, ext: str, parent: dict[str, Any] | None = None) -> dict[str, Any]:
    """Save `data` as a new generated file; returns {ok, file_id, name, url, bytes}."""
    if len(data) > MAX_OUTPUT:
        raise OpsError(f"the result is larger than {MAX_OUTPUT // (1024 * 1024)} MB")
    name = clean_name(title, ext)
    try:
        extracted = extract(data, name)
    except ExtractError as e:
        raise OpsError(f"the result cannot be stored: {e}") from e
    meta = store.save(
        data, name, extracted, source="derived" if parent else "generated", parent_deck_id=parent_deck_id(parent)
    )
    return {
        "ok": True,
        "file_id": meta["id"],
        "name": meta["name"],
        "url": store.download_url(meta["id"]),
        "bytes": meta["bytes"],
    }


def store_image(data: bytes, title: object, ext: str, parent: dict[str, Any] | None = None) -> dict[str, Any]:
    """Save a png/jpg result in the image store (it shows up as a deck image); returns {ok, file_id, name, url, bytes}."""
    if len(data) > min(MAX_OUTPUT, IMAGE_MAX):
        raise OpsError(f"the image is larger than {min(MAX_OUTPUT, IMAGE_MAX) // (1024 * 1024)} MB")
    mime = "image/png" if ext == "png" else "image/jpeg"
    insp = inspect_image(data, mime)
    meta = image_store.save(data, clean_name(title, ext), insp)
    return {
        "ok": True,
        "file_id": meta["id"],
        "name": meta["name"],
        "url": image_store.url_of(meta),
        "bytes": meta["bytes"],
    }


def unique_names(names: list[str]) -> list[str]:
    """Make file names unique (a.txt, a_2.txt, a_3.txt) after sanitising each one; keeps the order."""
    seen: set[str] = set()
    out = []
    for raw in names:
        base, dot, ext = raw.rpartition(".")
        stem, _, ext = clean_name(base if dot else raw, ext if dot and ext.isalnum() else "bin").rpartition(".")
        name, n = f"{stem}.{ext}", 1
        while name.lower() in seen:
            n += 1
            name = f"{stem}_{n}.{ext}"
        seen.add(name.lower())
        out.append(name)
    return out
