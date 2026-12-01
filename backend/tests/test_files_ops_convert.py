# backend/tests/test_files_ops_convert.py
"""convert_file: every supported pair, EXIF stripping, size and pixel caps, unsupported pairs."""

import asyncio
import io
import zipfile

from PIL import Image
from pypdf import PdfReader

from app.files import store
from app.files.extract import extract
from app.files.ops import convert_image
from app.files.ops.tools import register_file_ops_tools
from app.vision import store as images
from app.vision.images import inspect_image
from app.voice.tools import ToolRegistry
from tests.file_helpers import docx_bytes, epub_bytes, pdf_bytes, xlsx_bytes


def call(args: dict) -> dict:
    reg = ToolRegistry()
    register_file_ops_tools(reg)
    return asyncio.run(reg.tools["convert_file"].handler(args))


def put(name: str, raw: bytes) -> str:
    return store.save(raw, name, extract(raw, name))["id"]


def read(out: dict) -> bytes:
    path = store.original_path(out["file_id"])
    assert path is not None
    return path.read_bytes()


def jpeg_with_gps() -> bytes:
    im = Image.new("RGB", (40, 20), "red")
    exif = Image.Exif()
    exif[0x0112] = 6
    exif[0x8825] = {1: "N", 2: (50.0, 5.0, 0.0), 3: "E", 4: (14.0, 25.0, 0.0)}
    out = io.BytesIO()
    im.save(out, "JPEG", exif=exif)
    return out.getvalue()


def test_xlsx_to_csv_first_sheet_and_all_sheets_zip():
    fid = put("stock.xlsx", xlsx_bytes())
    out = call({"file_id": fid, "to": "csv"})
    assert out["ok"] and out["name"] == "stock.csv"
    assert read(out).decode("utf-8-sig").splitlines() == ["item,qty", "bolt,12", "nut,30"]
    zipped = call({"file_id": fid, "to": "csv", "all_sheets": True})
    names = zipfile.ZipFile(io.BytesIO(read(zipped))).namelist()
    assert zipped["name"] == "stock.zip" and names == ["Stock.csv", "Empty.csv"]


def test_csv_to_xlsx_and_json_to_csv():
    fid = put("t.csv", "jmeno;mesto\nZdeněk;Říčany\n".encode())
    out = call({"file_id": fid, "to": "xlsx"})
    table = extract(read(out), "t.xlsx")["tables"][0]
    assert table["columns"] == ["jmeno", "mesto"] and table["rows"] == [["Zdeněk", "Říčany"]]
    js = put("d.json", b'[{"a": 1, "b": "x"}, {"a": 2, "c": [1, 2]}]')
    assert read(call({"file_id": js, "to": "csv"})).decode("utf-8-sig").splitlines() == ["a,b,c", "1,x,", '2,,"[1, 2]"']
    bad = put("e.json", b'{"a": 1}')
    assert "flat objects" in call({"file_id": bad, "to": "csv"})["error"]
    assert "valid JSON" in call({"file_id": put("f.json", b"{nope"), "to": "csv"})["error"]


def test_docx_pdf_epub_to_text_and_markdown():
    doc = put("r.docx", docx_bytes())
    assert "# Intro" in read(call({"file_id": doc, "to": "md"})).decode()
    plain = read(call({"file_id": doc, "to": "txt"})).decode()
    assert "Intro\n" in plain and "#" not in plain
    pdf = put("p.pdf", pdf_bytes(2, "Hello"))
    assert "Hello page 2" in read(call({"file_id": pdf, "to": "txt"})).decode()
    assert call({"file_id": pdf, "to": "md"})["name"] == "p.md"
    assert "Alpha text" in read(call({"file_id": put("b.epub", epub_bytes()), "to": "txt"})).decode()


def test_txt_and_markdown_to_docx():
    txt = put("n.txt", b"# not a heading\nsecond line")
    out = extract(read(call({"file_id": txt, "to": "docx"})), "n.docx")
    assert "# not a heading" in out["text"] and "second line" in out["text"]
    md = put("m.md", b"# Real heading\n\n- item\n")
    assert "# Real heading" in extract(read(call({"file_id": md, "to": "word"})), "m.docx")["text"]


def test_image_to_pdf_png_jpg_strips_exif_and_gps():
    raw = jpeg_with_gps()
    img = images.save(raw, "photo.jpg", inspect_image(raw, "image/jpeg"))
    assert img["exif"]
    pdf = call({"file_id": img["id"], "to": "pdf"})
    assert pdf["ok"] and "EXIF" in pdf["note"] and len(PdfReader(io.BytesIO(read_image(pdf))).pages) == 1
    png = call({"file_id": img["id"], "to": "png"})
    jpg = call({"file_id": img["id"], "to": "jpeg"})
    for out, fmt in ((png, "PNG"), (jpg, "JPEG")):
        data = read_image(out)
        im = Image.open(io.BytesIO(data))
        assert im.format == fmt and im.size == (20, 40) and not im.getexif()  # rotated by orientation 6, tags dropped
        assert b"GPS" not in data and out["name"].startswith("photo")


def read_image(out: dict) -> bytes:
    from app.vision.store import uploads_dir

    if out["url"].startswith("/api/uploads/"):
        return (uploads_dir() / out["url"].rsplit("/", 1)[1]).read_bytes()
    return read(out)


def test_unsupported_pairs_list_the_supported_ones():
    fid = put("a.txt", b"hello")
    err = call({"file_id": fid, "to": "xlsx"})["error"]
    assert "cannot convert text to xlsx" in err and "xlsx to csv" in err and "image to pdf" in err
    assert "unknown" in call({"file_id": "deadbeef", "to": "csv"})["error"]
    assert "cannot convert" in call({"file_id": fid, "to": ""})["error"]


def test_image_caps_on_size_and_pixels(monkeypatch):
    big = Image.new("RGB", (30, 10), "blue")
    out = io.BytesIO()
    big.save(out, "PNG")
    monkeypatch.setattr(convert_image, "MAX_SIDE", 20)
    img = images.save(out.getvalue(), "w.png", inspect_image(out.getvalue(), "image/png"))
    assert "px on a side" in call({"file_id": img["id"], "to": "jpg"})["error"]
    monkeypatch.setattr(convert_image, "MAX_SIDE", 8000)
    monkeypatch.setattr(convert_image, "MAX_INPUT", 10)
    assert "larger than" in call({"file_id": img["id"], "to": "jpg"})["error"]
