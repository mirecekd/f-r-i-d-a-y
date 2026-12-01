# backend/app/files/ops/export.py
"""export_file: Markdown/rows/JSON -> md, txt, docx, xlsx, csv, json, pdf bytes (pure functions; storing is in tools.py)."""

import csv
import io
import json
from typing import Any

from app.files.ops import pdfwrite
from app.files.ops.mdparse import Block, bold_runs, parse
from app.files.ops.stored import OpsError

FORMATS = ("md", "txt", "docx", "xlsx", "csv", "json", "pdf")
MAX_COL_WIDTH = 60
MAX_ROWS = 100_000


def _text(content: Any) -> str:
    if not isinstance(content, str):
        raise OpsError("content must be Markdown text for md, txt, docx and pdf")
    return content


def rows_of(content: Any) -> list[list[Any]]:
    if not isinstance(content, list) or not all(isinstance(r, list) for r in content):
        raise OpsError("content must be a list of rows (a list of lists) for xlsx and csv")
    if len(content) > MAX_ROWS:
        raise OpsError(f"at most {MAX_ROWS} rows")
    return content


def to_docx(markdown: str, title: str, plain: bool = False) -> bytes:
    """Word document from Markdown; with `plain` every non-empty line is one paragraph and nothing is interpreted."""
    from docx import Document

    doc = Document()
    doc.core_properties.title = title[:200]
    blocks = [Block("para", ln.strip()) for ln in markdown.split("\n") if ln.strip()] if plain else parse(markdown)
    for b in blocks:
        if b.kind == "heading":
            doc.add_heading(b.text, min(b.level, 9))
        elif b.kind == "table":
            width = max(len(r) for r in b.rows)
            t = doc.add_table(rows=len(b.rows), cols=width)
            for y, row in enumerate(b.rows):
                for x, value in enumerate(row):
                    t.cell(y, x).text = value
        else:
            style = {"bullet": "List Bullet", "number": "List Number"}.get(b.kind)
            p = doc.add_paragraph(style=style)
            for text, bold in bold_runs(b.text):
                p.add_run(text).bold = bold or None
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def to_xlsx(rows: list[list[Any]], title: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = (title or "Sheet")[:31].replace("/", "_").replace("\\", "_").replace("?", "_").replace(
        "*", "_"
    ) or "Sheet"
    for r in rows:
        ws.append([v if isinstance(v, (int, float, bool)) or v is None else str(v) for v in r])
    for cell in ws[1] if rows else []:
        cell.font = Font(bold=True)
    for index in range(1, ws.max_column + 1):
        longest = max((len(str(c.value)) for c in ws[get_column_letter(index)] if c.value is not None), default=0)
        ws.column_dimensions[get_column_letter(index)].width = min(MAX_COL_WIDTH, max(8, longest + 2))
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def to_csv(rows: list[list[Any]]) -> bytes:
    out = io.StringIO(newline="")
    csv.writer(out, lineterminator="\r\n").writerows([["" if v is None else v for v in r] for r in rows])
    return out.getvalue().encode("utf-8-sig")


def build(content: Any, fmt: str, title: str) -> bytes:
    """Bytes of `content` in format `fmt`; raises OpsError for a bad format or content type."""
    fmt = str(fmt or "").lower().lstrip(".")
    if fmt not in FORMATS:
        raise OpsError(f"format must be one of {', '.join(FORMATS)}")
    if fmt in ("md", "txt"):
        return _text(content).encode("utf-8")
    if fmt == "docx":
        return to_docx(_text(content), title)
    if fmt == "pdf":
        return pdfwrite.markdown_pdf(_text(content), title)
    if fmt == "xlsx":
        return to_xlsx(rows_of(content), title)
    if fmt == "csv":
        return to_csv(rows_of(content))
    try:
        return json.dumps(content, ensure_ascii=False, indent=2).encode("utf-8")
    except (TypeError, ValueError) as e:
        raise OpsError(f"content is not valid JSON data ({e})") from e
