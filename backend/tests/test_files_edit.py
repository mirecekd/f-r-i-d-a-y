# backend/tests/test_files_edit.py
"""edit_file: deterministic operations on text, markdown, csv, json, docx and xlsx; always a NEW file (no model, no network)."""

import json

import pytest

from app.files import store
from tests.files_edit_helpers import make_edit, original, put


@pytest.fixture
def edit():
    return make_edit()


def test_text_replace_append_and_diff_and_original_untouched(edit):
    src = put("notes.txt", b"alpha beta\nalpha gamma\n")
    out = edit(src, [{"op": "replace_text", "find": "alpha", "replace": "ALPHA"}, {"op": "append", "text": "end"}])
    assert (
        out["applied"] == 2
        and out["skipped"] == []
        and out["name"] == "notes-edited.txt"
        and out["source_id"] == src["id"]
    )
    assert store.text_of(out["file_id"]) == "ALPHA beta\nalpha gamma\nend\n"
    assert "-alpha beta" in out["diff"] and "+ALPHA beta" in out["diff"] and len(out["diff"]) <= 3000
    assert original(src) == b"alpha beta\nalpha gamma\n" and store.text_of(src["id"]) == "alpha beta\nalpha gamma\n"
    new = store.load(out["file_id"])
    assert new and new["parent"] == src["id"] and new["provenance"] == "edit" and src["id"] in new["note"]
    assert store.load(src["id"]).get("parent") is None  # type: ignore[union-attr]


def test_replace_all_and_missing_text_is_skipped(edit):
    src = put("a.txt", b"x x x")
    out = edit(
        src,
        [
            {"op": "replace_text", "find": "x", "replace": "y", "all": True},
            {"op": "replace_text", "find": "zzz", "replace": ""},
        ],
    )
    assert store.text_of(out["file_id"]) == "y y y" and out["applied"] == 1 and "text not found" in out["skipped"][0]


def test_name_clash_counter_and_nothing_applied_saves_nothing(edit):
    src = put("n.md", b"# T\n")
    first = edit(src, [{"op": "append", "text": "a"}])
    second = edit(src, [{"op": "append", "text": "b"}])
    assert first["name"] == "n-edited.md" and second["name"] == "n-edited-2.md"
    count = len(store.list_files(100))
    bad = edit(src, [{"op": "explode"}])
    assert "error" in bad and bad["skipped"] and len(store.list_files(100)) == count


def test_unknown_op_and_non_dict_op_are_skipped_not_raised(edit):
    src = put("a.txt", b"hello")
    out = edit(src, ["rm -rf", {"op": "__class__"}, {"op": "append", "text": "!"}, {"op": "replace_text"}])
    assert out["applied"] == 1 and len(out["skipped"]) == 3 and "unknown" in out["skipped"][0]


def test_fifty_operation_cap_and_bad_ops_argument(edit):
    src = put("a.txt", b"hello")
    assert "at most 50" in edit(src, [{"op": "append", "text": "x"}] * 51)["error"]
    assert edit(src, [{"op": "append", "text": "x"}] * 50)["applied"] == 50
    assert "non-empty list" in edit(src, [])["error"] and "JSON list" in edit(src, "{nope")["error"]
    assert edit(src, '[{"op": "append", "text": "j"}]')["applied"] == 1  # a JSON string holding the list is accepted


def test_markdown_insert_after_heading_skips_code_fences(edit):
    src = put("d.md", b"# Top\ntext\n```\n## Fake\n```\n## Real\nbody\n")
    out = edit(
        src,
        [
            {"op": "insert_after", "heading": "Real", "text": "new line"},
            {"op": "insert_after", "heading": "Fake", "text": "q"},
        ],
    )
    assert out["applied"] == 1 and "heading not found" in out["skipped"][0]
    assert store.text_of(out["file_id"]).endswith("## Real\n\nnew line\n\nbody\n")
    assert (
        "insert_after works on Markdown"
        in edit(put("p.txt", b"x"), [{"op": "insert_after", "heading": "x", "text": "y"}])["skipped"][0]
    )


def test_csv_edit_keeps_encoding(edit):
    raw = "jmeno;mesto\nZdeněk;Říčany\n".encode("cp1250")
    out = edit(put("l.csv", raw), [{"op": "replace_text", "find": "Říčany", "replace": "Plzeň"}])
    assert original({"id": out["file_id"]}) == "jmeno;mesto\nZdeněk;Plzeň\n".encode("cp1250")


def test_json_set_path_and_invalid_results(edit):
    src = put("c.json", b'{"a": {"b": [1, 2]}, "n": 1}')
    out = edit(
        src,
        [
            {"op": "set_path", "path": "a.b.1", "value": 9},
            {"op": "set_path", "path": "x.y", "value": "z"},
            {"op": "set_path", "path": "a.b.5", "value": 1},
            {"op": "set_path", "path": "n..m", "value": 1},
            {"op": "set_path", "path": "n.k", "value": 1},
            {"op": "set_path", "path": "a"},
        ],
    )
    assert json.loads(store.text_of(out["file_id"])) == {"a": {"b": [1, 9]}, "n": 1, "x": {"y": "z"}}
    assert out["applied"] == 2 and len(out["skipped"]) == 4
    broken = edit(src, [{"op": "replace_text", "find": '"n": 1', "replace": '"n": '}])
    assert "invalid JSON" in broken["error"]
    assert json.loads(store.text_of(edit(src, [{"op": "set_path", "path": "a.b.2", "value": 3}])["file_id"]))["a"][
        "b"
    ] == [1, 2, 3]


def test_the_three_tools_are_registered_on_a_real_agent_session():
    from app import agent_wiring, main
    from app.voice.tools import ToolRegistry

    async def noop(m):
        pass

    session = agent_wiring.AgentSession(main.scene, noop, ToolRegistry())
    assert {"edit_file", "ocr_image", "transcribe_audio"} <= set(session.registry.tools)
    assert (
        session.registry.tools["transcribe_audio"].long
        and session.registry.tools["ocr_image"].scheduling == "WHEN_IDLE"
    )
