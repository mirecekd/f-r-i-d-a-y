# backend/tests/test_files_ops_batch.py
"""compare_files and bundle_files: diff cap, cell diff, zip dedupe, count and size caps."""

import asyncio
import io
import zipfile

from app.files import store
from app.files.extract import extract
from app.files.ops import batch
from app.files.ops.tools import register_file_ops_tools
from app.voice.tools import ToolRegistry
from tests.file_helpers import xlsx_bytes


def call(name: str, args: dict) -> dict:
    reg = ToolRegistry()
    register_file_ops_tools(reg)
    return asyncio.run(reg.tools[name].handler(args))


def put(name: str, raw: bytes) -> str:
    return store.save(raw, name, extract(raw, name))["id"]


def test_text_diff_shows_changes_and_identical_files():
    a, b = put("a.txt", b"one\ntwo\nthree\n"), put("b.txt", b"one\n2\nthree\n")
    out = call("compare_files", {"a_id": a, "b_id": b})
    assert out["ok"] and not out["identical"] and "-two" in out["diff"] and "+2" in out["diff"] and out["untrusted"]
    assert call("compare_files", {"a_id": a, "b_id": a})["identical"] is True


def test_text_diff_is_capped_at_6000_characters():
    a, b = (
        put("a.txt", "\n".join(f"a{i}" for i in range(3000)).encode()),
        put("b.txt", "\n".join(f"b{i}" for i in range(3000)).encode()),
    )
    out = call("compare_files", {"a_id": a, "b_id": b, "mode": "text"})
    assert len(out["diff"]) == batch.DIFF_CHARS and out["truncated"]


def test_table_diff_cell_level_for_xlsx_and_csv():
    a = put("a.csv", b"item,qty\nbolt,12\nnut,30\n")
    b = put("b.csv", b"item,qty\nbolt,13\nnut,30\nwasher,5\n")
    out = call("compare_files", {"a_id": a, "b_id": b, "mode": "table"})
    assert out["changed_cells"] == 3 and out["changes"][0] == {"row": 2, "col": 2, "a": "12", "b": "13"}
    assert out["rows"] == {"a": 3, "b": 4}
    x = put("s.xlsx", xlsx_bytes())
    same = call("compare_files", {"a_id": x, "b_id": x, "mode": "table"})
    assert same["identical"] and same["changed_cells"] == 0
    assert call("compare_files", {"a_id": x, "b_id": a, "mode": "table"})["identical"]  # same cells across xlsx and csv
    assert call("compare_files", {"a_id": x, "b_id": b, "mode": "table"})["changed_cells"] == 3


def test_compare_errors():
    a = put("a.txt", b"x")
    assert "no table" in call("compare_files", {"a_id": a, "b_id": a, "mode": "table"})["error"]
    assert "mode" in call("compare_files", {"a_id": a, "b_id": a, "mode": "x"})["error"]
    assert "unknown" in call("compare_files", {"a_id": a, "b_id": "deadbeef"})["error"]


def test_bundle_zips_originals_with_deduplicated_names():
    ids = [put("same.txt", b"one"), put("same.txt", b"two"), put("other.csv", b"a,b\n1,2\n")]
    out = call("bundle_files", {"file_ids": ids, "name": "../my bundle"})
    assert out["ok"] and out["name"] == "my_bundle.zip"
    path = store.original_path(out["file_id"])
    assert path is not None
    z = zipfile.ZipFile(io.BytesIO(path.read_bytes()))
    assert z.namelist() == ["same.txt", "same_2.txt", "other.csv"] and z.read("same_2.txt") == b"two"
    meta = store.load(out["file_id"])
    assert meta is not None and meta["source"] == "generated" and meta["kind"] == "zip"


def test_bundle_caps_and_errors(monkeypatch):
    f = put("a.txt", b"x")
    assert "non-empty" in call("bundle_files", {"file_ids": []})["error"]
    assert "at most 20" in call("bundle_files", {"file_ids": [f] * 21})["error"]
    assert "unknown" in call("bundle_files", {"file_ids": [f, "deadbeef"]})["error"]
    monkeypatch.setattr(batch, "MAX_BUNDLE_BYTES", 0)
    assert "in total" in call("bundle_files", {"file_ids": [f]})["error"]


def test_hostile_zip_member_names_are_flattened():
    f = put("..%2f..%2fevil.txt", b"x")
    out = call("bundle_files", {"file_ids": [f]})
    path = store.original_path(out["file_id"])
    assert path is not None
    names = zipfile.ZipFile(io.BytesIO(path.read_bytes())).namelist()
    assert len(names) == 1 and "/" not in names[0] and ".." not in names[0] and names[0].endswith("evil.txt")
    nasty = put("a\\..\\b.txt", b"y")
    path = store.original_path(call("bundle_files", {"file_ids": [nasty]})["file_id"])
    assert path is not None
    assert zipfile.ZipFile(io.BytesIO(path.read_bytes())).namelist() == [
        "a.b.txt"
    ]  # separators are stripped, never a path
