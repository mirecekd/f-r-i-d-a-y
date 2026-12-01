# backend/app/files/edit/docx_ops.py
"""Edit operations for docx through python-docx: styles are kept, replacements work across split runs."""

import io
from typing import Any

from docx import Document
from docx.text.paragraph import Paragraph

from app.files.edit.text_ops import text_arg


def _all_paragraphs(doc: Any) -> list[Paragraph]:
    out = list(doc.paragraphs)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                out.extend(cell.paragraphs)
    return out


def replace_in_paragraph(par: Paragraph, find: str, replace: str, everywhere: bool) -> int:
    """Replace `find` in the paragraph text across run boundaries; the replacement takes the style of the run it starts in."""
    done = 0
    start_at = 0
    while True:
        runs = par.runs
        full = "".join(r.text for r in runs)
        at = full.find(find, start_at)
        if at < 0 or (done and not everywhere):
            return done
        end, pos, first = at + len(find), 0, True
        for run in runs:
            lo, hi = pos, pos + len(run.text)
            pos = hi
            if hi <= at or lo >= end:
                continue
            keep_head, keep_tail = run.text[: max(at - lo, 0)], run.text[max(end - lo, 0) :] if end < hi else ""
            run.text = keep_head + (replace if first else "") + keep_tail
            first = False
        done += 1
        start_at = at + len(replace)


class DocxEditor:
    kinds = ("docx",)

    def __init__(self, raw: bytes, kind: str, allow_formulas: bool = False):
        self.doc = Document(io.BytesIO(raw))

    def op_replace_text(self, op: dict[str, Any]) -> None:
        find, replace = text_arg(op, "find"), text_arg(op, "replace", required=False)
        count = 0
        for par in _all_paragraphs(self.doc):
            count += replace_in_paragraph(par, find, replace, bool(op.get("all")))
            if count and not op.get("all"):
                break
        if not count:
            raise ValueError(f"text not found: {find[:40]!r}")

    def op_append_paragraph(self, op: dict[str, Any]) -> None:
        self.doc.add_paragraph(text_arg(op, "text"))

    def op_add_heading(self, op: dict[str, Any]) -> None:
        level = op.get("level", 1)
        if not isinstance(level, int) or isinstance(level, bool) or not 1 <= level <= 9:
            raise ValueError("level must be an integer 1-9")
        self.doc.add_heading(text_arg(op, "text"), level)

    def finish(self) -> bytes:
        out = io.BytesIO()
        self.doc.save(out)
        return out.getvalue()

    def diff(self) -> str | None:
        return None
