# backend/app/files/derived.py
"""Files made from other files (edited copies, OCR text, transcripts): stored through `store.save`, never over the source."""

import json
from typing import Any

from app.files import store
from app.files.extract import extract
from app.vision.store import uploads_dir

PART_CHARS = 6000
STEM_CHARS = 60


def unique_name(stem: str, suffix: str, ext: str) -> str:
    """`<stem><suffix>.<ext>`, with `-2`, `-3`, ... added before the extension while a stored file already has the name."""
    taken = {m["name"] for m in store.list_files(500)}
    base = f"{stem[:STEM_CHARS]}{suffix}"
    name, n = f"{base}.{ext}", 1
    while name in taken:
        n += 1
        name = f"{base}-{n}.{ext}"
    return name


def split_name(name: str) -> tuple[str, str]:
    """('report', 'docx') for 'report.docx'; the extension is '' when there is none."""
    stem, dot, ext = name.rpartition(".")
    return (stem, ext) if dot and stem else (name, "")


def save_derived(raw: bytes, name: str, provenance: str, parent_id: str, note: str, **extra: Any) -> dict[str, Any]:
    """Store `raw` as a NEW file that remembers its source: meta gets `provenance` and `parent` and a version note."""
    extracted = extract(raw, name)
    extracted["note"] = note
    meta = store.save(raw, name, extracted)
    meta.update({"provenance": provenance, "parent": parent_id, **extra})
    path = uploads_dir() / f"{meta['id']}.file.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(meta, ensure_ascii=False))
    tmp.replace(path)
    return meta


def find_derived(parent_id: str, provenance: str) -> dict[str, Any] | None:
    """The newest stored file made from `parent_id` by `provenance` (e.g. an earlier OCR text), if any."""
    return next(
        (m for m in store.list_files(500) if m.get("parent") == parent_id and m.get("provenance") == provenance), None
    )


def page(text: str, offset: int) -> dict[str, Any]:
    """One 6000-character window of `text` from `offset`, with the offset to ask for next (None at the end)."""
    chunk = text[offset : offset + PART_CHARS]
    end = offset + len(chunk)
    return {"offset": offset, "total_chars": len(text), "next_offset": end if end < len(text) else None, "text": chunk}
