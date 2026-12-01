# backend/tests/test_files_edit_office.py
"""edit_file on docx and xlsx, unsupported kinds and corrupt files (no model, no network)."""

import io

import pytest
from docx import Document
from openpyxl import load_workbook

from app.files import store
from app.files.edit.docx_ops import replace_in_paragraph
from tests.file_helpers import docx_bytes, pdf_bytes, xlsx_bytes
from tests.files_edit_helpers import make_edit, original, put


@pytest.fixture
def edit():
    return make_edit()


def test_docx_replace_across_runs_keeps_style_append_and_heading(edit):
    d = Document()
    p = d.add_paragraph()
    p.add_run("Hel").bold = True
    p.add_run("lo wor")
    p.add_run("ld")
    buf = io.BytesIO()
    d.save(buf)
    src = put("r.docx", buf.getvalue())
    out = edit(src, [{"op": "replace_text", "find": "Hello world", "replace": "Bye"}, {"op": "append_paragraph", "text": "tail"},
                     {"op": "add_heading", "text": "Sec", "level": 2}, {"op": "add_heading", "text": "x", "level": 99}])
    assert out["applied"] == 3 and len(out["skipped"]) == 1 and "diff" not in out
    doc = Document(io.BytesIO(original({"id": out["file_id"]})))
    assert doc.paragraphs[0].text == "Bye" and doc.paragraphs[0].runs[0].bold
    assert [x.text for x in doc.paragraphs[1:]] == ["tail", "Sec"] and doc.paragraphs[2].style.name == "Heading 2"  # type: ignore[union-attr]
    assert Document(io.BytesIO(original(src))).paragraphs[0].text == "Hello world"


def test_docx_replace_all_includes_tables_and_counts():
    d = Document(io.BytesIO(docx_bytes()))
    par = d.add_paragraph("a-a-a")
    assert replace_in_paragraph(par, "a", "aa", True) == 3 and par.text == "aa-aa-aa"
    assert replace_in_paragraph(par, "aa", "b", False) == 1 and par.text == "b-aa-aa"


def test_xlsx_set_cells_append_row_add_sheet_and_formulas_refused(edit):
    src = put("s.xlsx", xlsx_bytes())
    out = edit(src, [{"op": "set_cells", "sheet": "Stock", "cells": {"B2": 99, "c1": "new"}},
                     {"op": "set_cells", "sheet": "Stock", "cells": {"A9": "=1+1"}},
                     {"op": "set_cells", "cells": {"A1": "ok", "ZZZZ9": 1}},
                     {"op": "set_cells", "sheet": "Nope", "cells": {"A1": 1}},
                     {"op": "append_row", "sheet": "Stock", "values": ["screw", 5]}, {"op": "add_sheet", "name": "New"},
                     {"op": "add_sheet", "name": "Stock"}])
    assert out["applied"] == 3 and len(out["skipped"]) == 4 and any("formulas are refused" in s for s in out["skipped"])
    ws = load_workbook(io.BytesIO(original({"id": out["file_id"]})))
    stock = ws["Stock"]
    assert stock["B2"].value == 99 and stock["C1"].value == "new" and stock["A1"].value == "item"
    assert [c.value for c in stock[stock.max_row]][:2] == ["screw", 5] and stock.max_row == 4 and "New" in ws.sheetnames
    assert load_workbook(io.BytesIO(original(src)))["Stock"]["B2"].value == 12


def test_xlsx_formula_only_with_flag(edit):
    src = put("s.xlsx", xlsx_bytes())
    out = edit(src, [{"op": "set_cells", "sheet": "Stock", "cells": {"D1": "=B2+B3"}}], allow_formulas=True)
    assert out["applied"] == 1
    assert load_workbook(io.BytesIO(original({"id": out["file_id"]})))["Stock"]["D1"].value == "=B2+B3"


def test_unsupported_kind_unknown_file_and_corrupt_docx(edit):
    assert "cannot change pdf" in edit(put("a.pdf", pdf_bytes(1)), [{"op": "append", "text": "x"}])["error"]
    assert "unknown" in edit({"id": "nope"}, [{"op": "append", "text": "x"}])["error"]
    corrupt = store.save(b"PK\x03\x04junk", "bad.docx", {"kind": "docx", "title": "", "text": "", "truncated": False, "meta": {},
                                                      "tables": [], "outline": []})
    assert "could not be edited" in edit(corrupt, [{"op": "append_paragraph", "text": "x"}])["error"]
