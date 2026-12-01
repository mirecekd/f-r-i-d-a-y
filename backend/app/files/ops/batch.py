# backend/app/files/ops/batch.py
"""compare_files (text diff or first-sheet cell diff) and bundle_files (zip of up to 20 stored files)."""

import difflib
import io
import zipfile
from typing import Any

from app.files import store
from app.files.ops.convert import xlsx_rows
from app.files.ops.stored import OpsError, unique_names

DIFF_CHARS = 6000
CELL_DIFFS = 100
MAX_BUNDLE_FILES = 20
MAX_BUNDLE_BYTES = 50 * 1024 * 1024


def text_diff(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    la, lb = store.text_of(a["id"]).splitlines(), store.text_of(b["id"]).splitlines()
    diff = "\n".join(difflib.unified_diff(la, lb, a["name"], b["name"], lineterm="", n=2))
    return {"identical": not diff, "diff": diff[:DIFF_CHARS], "truncated": len(diff) > DIFF_CHARS}


def _grid(meta: dict[str, Any]) -> list[list[Any]]:
    path = store.original_path(meta["id"])
    if meta["kind"] == "xlsx" and path is not None:
        sheets = xlsx_rows(path.read_bytes())
        return sheets[0][1] if sheets else []
    tables = meta.get("tables") or []
    if not tables:
        raise OpsError(f"{meta['name']} has no table; use mode=text")
    return [tables[0]["columns"], *tables[0]["rows"]]


def table_diff(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    ga, gb = _grid(a), _grid(b)
    changes: list[dict[str, Any]] = []
    total = 0
    for y in range(max(len(ga), len(gb))):
        ra, rb = ga[y] if y < len(ga) else [], gb[y] if y < len(gb) else []
        for x in range(max(len(ra), len(rb))):
            va = ra[x] if x < len(ra) else None
            vb = rb[x] if x < len(rb) else None
            if str(va if va is not None else "") != str(vb if vb is not None else ""):
                total += 1
                if len(changes) < CELL_DIFFS:
                    changes.append(
                        {
                            "row": y + 1,
                            "col": x + 1,
                            "a": None if va is None else str(va)[:100],
                            "b": None if vb is None else str(vb)[:100],
                        }
                    )
    return {
        "identical": total == 0,
        "changed_cells": total,
        "changes": changes,
        "shown": len(changes),
        "rows": {"a": len(ga), "b": len(gb)},
    }


def compare(a: dict[str, Any], b: dict[str, Any], mode: object) -> dict[str, Any]:
    mode = str(mode or "text").lower()
    if mode not in ("text", "table"):
        raise OpsError("mode must be text or table")
    return {
        "ok": True,
        "mode": mode,
        "a": a["name"],
        "b": b["name"],
        **(text_diff(a, b) if mode == "text" else table_diff(a, b)),
    }


def bundle(metas: list[dict[str, Any]]) -> bytes:
    """Zip of the original files with de-duplicated names; refuses more than 20 files or 50 MB in total."""
    if not metas:
        raise OpsError("file_ids is empty")
    if len(metas) > MAX_BUNDLE_FILES:
        raise OpsError(f"at most {MAX_BUNDLE_FILES} files per bundle")
    if sum(int(m["bytes"]) for m in metas) > MAX_BUNDLE_BYTES:
        raise OpsError(f"the files are larger than {MAX_BUNDLE_BYTES // (1024 * 1024)} MB in total")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, meta in zip(unique_names([m["name"] for m in metas]), metas, strict=True):
            path = store.original_path(meta["id"])
            if path is None:
                raise OpsError(f"the original of {meta['name']} is missing")
            z.writestr(name, path.read_bytes())
    return out.getvalue()
