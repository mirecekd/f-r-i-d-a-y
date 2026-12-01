# backend/app/files/edit/tools.py
"""The edit_file model tool: a JSON list of validated operations applied to a stored file, saved as a NEW file."""

import asyncio
import json
import re
from collections.abc import Callable
from typing import Any

from app.files import store
from app.files.derived import save_derived, split_name, unique_name
from app.files.edit.docx_ops import DocxEditor
from app.files.edit.text_ops import EditError, JsonEditor, TextEditor
from app.files.edit.xlsx_ops import XlsxEditor
from app.files.tools import find_file
from app.voice.tools import Tool, ToolRegistry

MAX_OPS = 50
EDITORS: dict[str, Callable[..., Any]] = {
    "text": TextEditor,
    "markdown": TextEditor,
    "csv": TextEditor,
    "json": JsonEditor,
    "docx": DocxEditor,
    "xlsx": XlsxEditor,
}
_OP_NAME = re.compile(r"^[a-z_]{1,30}$")
DESCRIPTION = (
    "Change a stored file by applying a list of operations; the result is saved as a NEW file '<name>-edited.<ext>' "
    "and the original is never touched. `ops` is a JSON list (max 50) of {op, ...}. "
    "txt/md/csv: replace_text{find,replace,all?}, append{text}, insert_after{heading,text} (md only). "
    "json: replace_text, append, set_path{path:'a.b.0.c', value}. "
    "docx: replace_text{find,replace,all?}, append_paragraph{text}, add_heading{text,level?}. "
    "xlsx: set_cells{sheet?, cells:{A1:value}}, append_row{sheet?, values:[...]}, add_sheet{name}; formulas are refused "
    "unless allow_formulas=true. Unknown or impossible operations are skipped with a reason. Returns file_id, name, "
    "applied, skipped and, for text files, a short diff."
)


def parse_ops(raw: Any) -> list[Any]:
    """The `ops` argument as a list; a JSON string holding a list is accepted too. Raises EditError."""
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            raise EditError("ops must be a JSON list of operations") from None
    if not isinstance(raw, list) or not raw:
        raise EditError("ops must be a non-empty list of {op, ...} objects")
    if len(raw) > MAX_OPS:
        raise EditError(f"at most {MAX_OPS} operations per call; split the edit")
    return raw


def apply_ops(editor: Any, ops: list[Any]) -> tuple[int, list[str]]:
    """Run every op on the editor; returns (applied, skip reasons). An op that fails changes nothing."""
    applied, skipped = 0, []
    for n, op in enumerate(ops, 1):
        name = op.get("op") if isinstance(op, dict) else None
        method = getattr(editor, f"op_{name}", None) if isinstance(name, str) and _OP_NAME.match(name) else None
        if method is None:
            skipped.append(f"op {n}: unknown or unsupported operation {str(name)[:30]!r} for this file")
            continue
        try:
            method(op)
            applied += 1
        except (ValueError, TypeError, KeyError, IndexError) as e:
            skipped.append(f"op {n} ({name}): {e}"[:200])
    return applied, skipped


def register_edit_tools(registry: ToolRegistry) -> None:
    async def edit_file(args: dict[str, Any]) -> dict[str, Any]:
        meta, error = find_file(args)
        if meta is None:
            return {"error": error}
        make = EDITORS.get(meta["kind"])
        path = store.original_path(meta["id"])
        if make is None or path is None:
            return {"error": f"edit_file cannot change {meta['kind']} files; it supports {', '.join(sorted(EDITORS))}"}
        try:
            ops = parse_ops(args.get("ops"))
            raw = await asyncio.to_thread(path.read_bytes)
            return await asyncio.to_thread(edit_and_save, make, raw, meta, ops, args.get("allow_formulas") is True)
        except EditError as e:
            return {"error": str(e)}
        except Exception as e:  # a corrupt docx/xlsx must not break the tool loop
            return {"error": f"the file could not be edited: {type(e).__name__}"}

    registry.register(
        Tool(
            "edit_file",
            DESCRIPTION,
            {
                "type": "object",
                "properties": {
                    "file_id": {
                        "type": "string",
                        "description": "id from list_files (8+ char prefix works) or the file name",
                    },
                    "ops": {
                        "type": "array",
                        "maxItems": MAX_OPS,
                        "items": {"type": "object"},
                        "description": "operations, each {op: name, ...arguments}",
                    },
                    "allow_formulas": {
                        "type": "boolean",
                        "description": "xlsx only: allow cell values starting with '='; default false",
                    },
                },
                "required": ["file_id", "ops"],
            },
            edit_file,
        )
    )


def edit_and_save(
    make: Callable[..., Any], raw: bytes, meta: dict[str, Any], ops: list[Any], allow_formulas: bool
) -> dict[str, Any]:
    editor = make(raw, meta["kind"], allow_formulas)
    applied, skipped = apply_ops(editor, ops)
    if not applied:
        return {
            "ok": False,
            "applied": 0,
            "skipped": skipped,
            "error": "no operation could be applied; nothing was saved",
        }
    stem, ext = split_name(meta["name"])
    name = unique_name(stem, "-edited", ext or "txt")
    new = save_derived(
        editor.finish(), name, "edit", meta["id"], f"edited copy of {meta['name']} (source file {meta['id']})"
    )
    out: dict[str, Any] = {
        "ok": True,
        "file_id": new["id"],
        "name": new["name"],
        "source_id": meta["id"],
        "applied": applied,
        "skipped": skipped,
    }
    diff = editor.diff()
    if diff is not None:
        out["diff"] = diff
    return out
