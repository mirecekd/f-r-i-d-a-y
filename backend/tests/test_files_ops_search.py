# backend/tests/test_files_ops_search.py
"""search_files: passages inside stored files, accent folding, FTS-off scan, hostile queries, backfill, removal."""

import asyncio

from app.deck import chunks, hooks, stored
from app.files import store
from app.files.extract import extract
from app.files.ops import search
from app.files.ops.snippet import snippet_of
from app.vision.store import uploads_dir
from tests.file_helpers import docx_bytes, pdf_bytes


def put(name: str, raw: bytes) -> dict:
    return store.save(raw, name, extract(raw, name))


def test_finds_a_phrase_inside_a_pdf_page_a_docx_paragraph_and_a_csv_row():
    pdf = put("a.pdf", pdf_bytes(2, "Invoice zebra"))
    doc = put("b.docx", docx_bytes())
    csv = put("c.csv", b"item,qty\nwidget,5\nsprocket,9\n")
    assert search.search_files("zebra")["results"][0]["file_id"] == pdf["id"]
    hit = search.search_files("paragraph")["results"][0]
    assert hit["file_id"] == doc["id"] and "[paragraph]" in hit["snippet"]
    hit = search.search_files("sprocket", kinds=["csv"])["results"][0]
    assert hit["file_id"] == csv["id"] and hit["kind"] == "csv" and "[sprocket]" in hit["snippet"]
    assert search.search_files("sprocket", kinds=["pdf"])["results"] == []


def test_czech_accents_are_folded_both_ways():
    f = put("cz.txt", "Příliš žluťoučký kůň úpěl ďábelské ódy".encode())
    assert search.search_files("zlutoucky kun")["results"][0]["file_id"] == f["id"]
    g = put("plain.txt", b"zlutoucky kun without accents")
    ids = {h["file_id"] for h in search.search_files("žluťoučký")["results"]}
    assert ids == {f["id"], g["id"]}


def test_fts_off_falls_back_to_a_scan(monkeypatch):
    f = put("cz.txt", "Příliš žluťoučký kůň".encode())
    monkeypatch.setenv("FRIDAY_DECK_NO_FTS", "1")
    out = search.search_files("zlutoucky")
    assert out["indexed_with"] == "scan" and out["results"][0]["file_id"] == f["id"]
    assert search.search_files("neexistuje")["results"] == []


def test_hostile_queries_never_reach_fts_syntax():
    put("a.txt", b"alpha beta gamma")
    for q in ['"', "alpha OR", "alpha AND NOT", "* ^ - ( ) :", "NEAR(alpha beta)", 'a" OR "b', "x" * 5000]:
        assert search.search_files(q).get("error") or search.search_files(q)["ok"]
    assert search.search_files("   ")["error"]
    assert search.search_files(None)["error"]
    assert len(search.clean_query("w " * 100)) == 8
    assert search.search_files("alpha", limit="bad")["ok"]


def test_limit_is_capped_and_two_hits_per_file():
    for i in range(12):
        put(f"f{i}.txt", b"needle " + b"padding " * 300 + b"needle again")
    out = search.search_files("needle", limit=99)
    assert len(out["results"]) == 8
    assert len(search.search_files("needle", limit=0)["results"]) == 1


def test_chunks_overlap_and_are_capped():
    parts = chunks.split("x" * 2000)
    assert [len(p) for p in parts] == [800, 800, 600]
    assert parts[1].startswith("x" * 100)
    assert len(chunks.split("word " * 100_000)) == chunks.MAX_CHUNKS


def test_backfill_indexes_files_stored_before_the_index_and_reports_progress():
    f = put("old.txt", b"legacy treasure inside")
    chunks.drop_file(f["id"])
    search._jobs.clear()
    out = search.search_files("treasure")
    assert out["results"][0]["file_id"] == f["id"]
    assert out["backfill"]["total"] == 1 and out["backfill"]["done"] == 1
    assert f["id"] in chunks.indexed_ids()


def test_removing_a_file_drops_its_chunks_and_missing_files_are_skipped():
    f = put("gone.txt", b"ephemeral phrase")
    assert search.search_files("ephemeral")["results"]
    assert stored.delete_stored("file", f["id"])
    assert f["id"] not in chunks.indexed_ids()
    assert search.search_files("ephemeral")["results"] == []
    g = put("g.txt", b"ghost phrase")
    for p in uploads_dir().glob(f"{g['id']}*"):
        p.unlink()
    assert search.search_files("ghost")["results"] == []
    assert g["id"] not in chunks.indexed_ids()


def test_snippet_marks_the_whole_word_with_folded_matching():
    snip, count = snippet_of("Dlouhý text s Žlutým slovem uprostřed", ["zlut"])
    assert "[Žlutým]" in snip and count == 1
    assert snippet_of("nothing here", ["zzz"])[1] == 0


def test_the_tool_wraps_the_search_off_the_event_loop():
    from app.files.ops.tools import register_file_ops_tools
    from app.voice.tools import ToolRegistry

    reg = ToolRegistry()
    register_file_ops_tools(reg)
    put("t.txt", b"tool phrase here")
    out = asyncio.run(reg.tools["search_files"].handler({"query": "phrase"}))
    assert out["ok"] and out["untrusted"] and out["results"]
    assert hooks.chunks is chunks
