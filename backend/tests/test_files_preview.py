# backend/tests/test_files_preview.py
"""File previews: renderer per kind, stored PNG and route, deck hook thumb_url, backfill, failure isolation."""

import io
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from file_helpers import docx_bytes, epub_bytes, pdf_bytes, xlsx_bytes, zip_bytes
from PIL import Image

from app import deck
from app.deck import hooks
from app.files import store
from app.files.card import entity_args
from app.files.extract import extract
from app.files.preview import backfill, stored
from app.files.preview.pdf import first_page
from app.files.preview.render import MAX_BYTES, preview_png
from app.files.preview.routes import router
from app.vision.store import uploads_dir

JSON_RAW = b'{"a": 1, "list": [1, 2, 3]}\n'
CODE_RAW = b"def f(x):\n    if x:\n        return x + 1\n    return 0\n"
CASES = {
    "pdf": (pdf_bytes(), "a.pdf"), "docx": (docx_bytes(), "r.docx"), "xlsx": (xlsx_bytes(), "s.xlsx"),
    "epub": (epub_bytes(), "b.epub"), "zip": (zip_bytes(), "z.zip"), "csv": (b"a,b\n1,2\n3,4\n", "t.csv"),
    "text": (b"Hello world. " * 40, "n.txt"), "code": (CODE_RAW, "m.py"), "json": (JSON_RAW, "d.json"),
    "markdown": (b"# Head\n\nSome words here.\n", "r.md"),
}


def meta_of(raw: bytes, name: str) -> tuple[dict, str]:
    e = extract(raw, name)
    return {"name": name, "kind": e["kind"], "title": e["title"], "meta": e["meta"], "tables": e["tables"]}, e["text"]


def body_ink(img: Image.Image) -> int:
    """Non-white pixels in the body area (below the title strip, above the footer)."""
    rgb = img.convert("RGB")
    return sum(1 for y in range(40, 190) for x in range(2, 318) if rgb.getpixel((x, y)) != (255, 255, 255))


def bar_colour(img: Image.Image) -> tuple[int, ...]:
    pixel = img.convert("RGB").getpixel((160, 6))
    assert isinstance(pixel, tuple)
    return pixel


@pytest.mark.parametrize("key", list(CASES))
def test_preview_png_for_each_kind(key):
    meta, text = meta_of(*CASES[key])
    png = preview_png(meta["kind"], text, meta)
    img = Image.open(io.BytesIO(png))
    assert img.format == "PNG" and img.size == (320, 220)
    assert len(png) < MAX_BYTES
    assert body_ink(img) > 20
    assert preview_png(meta["kind"], text, meta) == png


def test_audio_waveform_and_top_bar_colour():
    png = preview_png("audio", "", {"name": "voice.mp3", "meta": {}})
    img = Image.open(io.BytesIO(png)).convert("RGB")
    assert body_ink(img) > 100
    pdf_meta, pdf_text = meta_of(*CASES["pdf"])
    pdf_img = Image.open(io.BytesIO(preview_png("pdf", pdf_text, pdf_meta))).convert("RGB")
    docx_meta, docx_text = meta_of(*CASES["docx"])
    docx_img = Image.open(io.BytesIO(preview_png("docx", docx_text, docx_meta))).convert("RGB")
    pdf_bar, docx_bar = bar_colour(pdf_img), bar_colour(docx_img)
    assert pdf_bar != docx_bar
    assert pdf_bar[0] > pdf_bar[2]


def test_non_ascii_text_and_empty_text_do_not_fail():
    meta = {"name": "Zdeněk Říčany.txt", "meta": {}}
    for text in ("Příliš žluťoučký kůň úpěl ďábelské ódy " * 20, "", "\n\n"):
        assert Image.open(io.BytesIO(preview_png("text", text, meta))).size == (320, 220)


def test_first_page_text_comes_from_the_stored_marker_text():
    assert first_page("[page 1]\nOne\n\n[page 2]\nTwo") == "One"
    assert first_page("[page 1]\n\n[page 2]\nTwo") == "Two"
    assert first_page("no markers") == "no markers"


def test_pdf_preview_shows_only_the_first_page():
    meta, text = meta_of(*CASES["pdf"])
    assert "page 2" in text
    only_first = preview_png("pdf", "[page 1]\n" + text.split("[page 2]")[0].split("\n", 1)[1], meta)
    assert preview_png("pdf", text, meta) == only_first


def save_file(raw: bytes, name: str) -> dict:
    return store.save(raw, name, extract(raw, name))


def test_save_writes_preview_registers_thumb_and_flags_sidecar():
    meta = save_file(*CASES["docx"])
    assert (uploads_dir() / f"{meta['id']}.preview.png").is_file()
    item = deck.find("file", meta["id"])
    assert item is not None and item["thumb_url"] == f"/api/previews/{meta['id']}.png"
    saved = store.load(meta["id"])
    assert saved is not None and saved["preview_done"] is True
    assert entity_args(saved)["thumb"] == item["thumb_url"]


def test_failing_renderer_does_not_break_save(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("render failed")

    monkeypatch.setattr(stored, "preview_png", boom)
    meta = save_file(*CASES["pdf"])
    assert store.load(meta["id"]) is not None
    item = deck.find("file", meta["id"])
    assert item is not None and not item["thumb_url"]
    monkeypatch.setattr(stored, "write_preview", boom)
    assert hooks._file_preview({"id": "0" * 32}, "") is None
    assert store.load(save_file(*CASES["csv"])["id"]) is not None


def test_route_serves_valid_id_and_rejects_everything_else():
    meta = save_file(*CASES["xlsx"])
    app = FastAPI()
    app.include_router(router)
    c = TestClient(app)
    r = c.get(f"/api/previews/{meta['id']}.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert r.headers["x-content-type-options"] == "nosniff" and "max-age" in r.headers["cache-control"]
    assert Image.open(io.BytesIO(r.content)).size == (320, 220)
    for bad in ("..%2f..%2fetc%2fpasswd", f"{meta['id']}.jpg", "../x.png", "abc.png", f"{'0' * 32}.png", f"{meta['id']}.preview.png"):
        assert c.get(f"/api/previews/{bad}").status_code == 404


def test_backfill_renders_old_files_once(monkeypatch):
    meta = save_file(*CASES["csv"])
    folder = uploads_dir()
    (folder / f"{meta['id']}.preview.png").unlink()
    sidecar = folder / f"{meta['id']}.file.json"
    data = json.loads(sidecar.read_text())
    data.pop("preview_done")
    sidecar.write_text(json.dumps(data))
    assert backfill.run() == 1
    assert (folder / f"{meta['id']}.preview.png").is_file()
    assert json.loads(sidecar.read_text())["preview_done"] is True
    item = deck.find("file", meta["id"])
    assert item is not None and item["thumb_url"] == f"/api/previews/{meta['id']}.png"
    assert backfill.run() == 0
    backfill._started.clear()
    thread = backfill.ensure_started()
    assert thread is not None
    thread.join(5)
    assert backfill.ensure_started() is None


def test_huge_single_word_and_huge_text_render_quickly():
    import time

    start = time.monotonic()
    for text in ("x" * 200_000, "word " * 100_000, "y" * 5000 + "\n" + "z" * 100_000):
        for kind in ("text", "code", "pdf"):
            assert Image.open(io.BytesIO(preview_png(kind, text, {"name": "big.txt", "meta": {}}))).size == (320, 220)
    assert time.monotonic() - start < 5
