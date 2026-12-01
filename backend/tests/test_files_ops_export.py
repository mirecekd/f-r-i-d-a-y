# backend/tests/test_files_ops_export.py
"""export_file: roundtrips through the real extractors, pdf text read back by pypdf, names and caps."""

import asyncio
import csv
import io
import json

import pytest
from pypdf import PdfReader

from app.files import store
from app.files.extract import extract
from app.files.ops import export, pdfwrite
from app.files.ops.stored import OpsError, clean_name
from app.files.ops.tools import register_file_ops_tools
from app.voice.tools import ToolRegistry

MD = "# Title\n\nIntro with **bold** words.\n\n## Parts\n\n- bolt\n- nut\n1. first\n\n| Name | Qty |\n|---|---|\n| Bolt | 12 |\n"


def call(name: str, args: dict) -> dict:
    reg = ToolRegistry()
    register_file_ops_tools(reg)
    return asyncio.run(reg.tools[name].handler(args))


def test_docx_roundtrip_keeps_headings_lists_and_tables():
    out = extract(export.build(MD, "docx", "T"), "t.docx")
    assert out["kind"] == "docx"
    assert "# Title" in out["text"] and "## Parts" in out["text"] and "Intro with bold words." in out["text"]
    assert out["tables"][0]["rows"] == [["Bolt", "12"]] and out["tables"][0]["columns"] == ["Name", "Qty"]
    from docx import Document

    doc = Document(io.BytesIO(export.build(MD, "docx", "T")))
    assert any(r.bold and r.text == "bold" for p in doc.paragraphs for r in p.runs)
    styles = [p.style.name for p in doc.paragraphs if p.style is not None and p.text in ("bolt", "first")]
    assert styles == ["List Bullet", "List Number"]


def test_xlsx_cells_header_and_width_cap():
    rows = [["item", "qty"], ["bolt", 12], ["x" * 500, None]]
    raw = export.build(rows, "xlsx", "Stock/1")
    out = extract(raw, "s.xlsx")
    assert out["tables"][0]["columns"] == ["item", "qty"] and out["tables"][0]["rows"][0] == ["bolt", "12"]
    from openpyxl import load_workbook

    ws = load_workbook(io.BytesIO(raw)).active
    assert ws is not None and ws["A1"].font.bold and ws.column_dimensions["A"].width == export.MAX_COL_WIDTH
    assert ws.title == "Stock_1" and ws["B2"].value == 12


def test_csv_quotes_commas_quotes_and_newlines():
    raw = export.build([["a", "b"], ['x,"y"', "line1\nline2"], [None, 3]], "csv", "t")
    assert list(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""))) == [
        ["a", "b"],
        ['x,"y"', "line1\nline2"],
        ["", "3"],
    ]
    assert extract(raw, "t.csv")["kind"] == "csv"


def test_json_md_txt_and_content_type_errors():
    assert json.loads(export.build({"a": [1, "ž"]}, "json", "t")) == {"a": [1, "ž"]}
    assert export.build("# x", "md", "t") == b"# x" and export.build("plain", ".TXT", "t") == b"plain"
    with pytest.raises(OpsError, match="Markdown"):
        export.build([["a"]], "docx", "t")
    with pytest.raises(OpsError, match="rows"):
        export.build("text", "csv", "t")
    with pytest.raises(OpsError, match="rows"):
        export.build([1, 2], "xlsx", "t")
    with pytest.raises(OpsError, match="format"):
        export.build("x", "exe", "t")
    with pytest.raises(OpsError, match="JSON"):
        export.build({"a": object()}, "json", "t")


def test_pdf_text_is_read_back_by_pypdf_with_czech_transliterated_and_paged():
    raw = pdfwrite.markdown_pdf(
        "# Zprava\nPříliš žluťoučký kůň (test) \\ end\n" + "\n".join(f"line {i}" for i in range(120)), "Název"
    )
    reader = PdfReader(io.BytesIO(raw))
    text = "\n".join(p.extract_text() for p in reader.pages)
    assert "Zprava" in text and "Prilis zlutoucky kun (test) \\ end" in text and "line 119" in text
    assert len(reader.pages) >= 3 and reader.metadata is not None and reader.metadata.title == "Nazev"
    long_line = pdfwrite.markdown_pdf("word " * 400)
    assert all(
        len(ln) < 130 for ln in "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(long_line)).pages).split("\n")
    )
    assert extract(raw, "z.pdf")["kind"] == "pdf"


def test_pdf_page_cap_and_empty_input():
    big = pdfwrite.markdown_pdf("line\n" * 100_000)
    assert len(PdfReader(io.BytesIO(big)).pages) == pdfwrite.MAX_PAGES
    assert len(PdfReader(io.BytesIO(pdfwrite.markdown_pdf(""))).pages) == 1


def test_hostile_names_are_sanitised():
    assert clean_name("../../etc/passwd", "txt") == "etc_passwd.txt"
    assert clean_name("Zpráva č. 1 <b>.docx", "docx") == "Zprava_c._1_b.docx"
    assert clean_name("", "md") == "file.md" and clean_name("...", "md") == "file.md"
    assert "/" not in clean_name("a/b\\c\x00d", "csv") and len(clean_name("n" * 500, "csv")) <= 84


def test_tool_stores_a_generated_file_with_provenance_and_url():
    src = store.save(b"src", "src.txt", extract(b"src", "src.txt"))
    out = call("export_file", {"title": "../My Report", "content": MD, "format": "docx", "from_file_id": src["id"]})
    assert (
        out["ok"]
        and out["name"] == "My_Report.docx"
        and out["url"] == f"/api/files/{out['file_id']}"
        and out["bytes"] > 1000
    )
    meta = store.load(out["file_id"])
    assert meta is not None and meta["source"] == "derived" and meta["kind"] == "docx"
    from app.deck import registry
    from app.deck.items import item_id

    item = registry.get(item_id("file", out["file_id"]))
    assert item is not None and item["source"] == "derived" and item["parent_ids"] == [item_id("file", src["id"])]
    assert call("export_file", {"title": "x", "content": "t", "format": "md"})["ok"]
    assert "error" in call("export_file", {"title": "x", "content": "t", "format": "md", "from_file_id": "nope"})
    assert "error" in call("export_file", {"title": "x", "content": 5, "format": "pdf"})


def test_size_cap_refuses_big_results(monkeypatch):
    monkeypatch.setattr("app.files.ops.stored.MAX_OUTPUT", 100)
    assert "larger" in call("export_file", {"title": "x", "content": "y" * 500, "format": "txt"})["error"]
