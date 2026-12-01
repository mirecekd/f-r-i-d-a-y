# backend/tests/test_files_transcribe.py
"""ocr_image and transcribe_audio with a fake llm and a fake google-genai client (no network, no real model)."""

import asyncio

import pytest

from app.files import store
from app.files.transcribe import ocr
from app.vision import store as image_store
from tests.file_helpers import pdf_bytes
from tests.files_transcribe_helpers import make_tools_for, put_file, put_image


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def tools_for(monkeypatch):
    return make_tools_for(monkeypatch)


def test_ocr_sends_strict_prompt_and_image_stores_txt_with_parent(tools_for):
    build, calls = tools_for
    img = put_image()
    out = run(build("Total 12\n| a | b |").tools["ocr_image"].handler({"image_id": img["id"]}))
    system = calls[0]["messages"][0]["content"]
    for phrase in (
        "Transcribe all visible text exactly",
        "keep line breaks",
        "tables as Markdown tables",
        "[?]",
        "do not translate",
    ):
        assert phrase in system
    parts = calls[0]["messages"][1]["content"]
    assert parts[1]["type"] == "image_url" and parts[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert out["ok"] and out["uncertain"] is False and out["name"] == "scan-ocr.txt" and out["source_id"] == img["id"]
    assert "Total 12" in out["content"] and out["next_offset"] is None
    saved = store.load(out["file_id"])
    assert saved and saved["parent"] == img["id"] and saved["provenance"] == "ocr" and saved["kind"] == "text"
    assert store.text_of(out["file_id"]) == "Total 12\n| a | b |"
    assert image_store.load_meta(img["id"])["name"] == "scan.png"  # type: ignore[index]


def test_ocr_prose_reply_is_flagged_uncertain(tools_for):
    build, _ = tools_for
    out = run(
        build("I'm sorry, but I cannot read the text in this image.")
        .tools["ocr_image"]
        .handler({"image_id": put_image()["id"]})
    )
    assert out["uncertain"] is True and "verify" in out["warning"]
    assert ocr.looks_like_prose("The image shows a cat") and not ocr.looks_like_prose("Invoice 2024\nTotal")


def test_ocr_no_text_stores_nothing_and_language_hint_is_sent(tools_for):
    build, calls = tools_for
    before = len(store.list_files(50))
    out = run(build("[NO TEXT]").tools["ocr_image"].handler({"image_id": put_image()["id"], "lang": "cs"}))
    assert out["text_found"] is False and len(store.list_files(50)) == before
    assert "cs" in calls[0]["messages"][1]["content"][0]["text"]


def test_ocr_parts_offset_and_reuse_of_the_stored_result(tools_for):
    build, calls = tools_for
    reg = build("x" * 13000)
    img = put_image()
    first = run(reg.tools["ocr_image"].handler({"image_id": img["id"]}))
    assert len(calls) == 1 and first["next_offset"] == 6000 and first["total_chars"] == 13000
    second = run(reg.tools["ocr_image"].handler({"image_id": img["id"], "offset": 12000}))
    assert len(calls) == 1 and second["reused"] and second["next_offset"] is None and second["offset"] == 12000
    assert run(reg.tools["ocr_image"].handler({"image_id": img["id"], "force": True}))["ok"] and len(calls) == 2
    assert "offset must be" in run(reg.tools["ocr_image"].handler({"image_id": img["id"], "offset": "x"}))["error"]


def test_ocr_refuses_unknown_image_and_non_image_file(tools_for):
    build, calls = tools_for
    reg = build()
    assert "unknown" in run(reg.tools["ocr_image"].handler({"image_id": "nope"}))["error"]
    assert "error" in run(reg.tools["ocr_image"].handler({"image_id": put_file("a.pdf", pdf_bytes(1))["id"]}))
    assert not calls
