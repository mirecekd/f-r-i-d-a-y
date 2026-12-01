# backend/tests/test_recordings.py
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def hand(n: int = 21, handedness: str = "Right") -> dict:
    return {"handedness": handedness, "score": 0.9, "landmarks": [[0.1, 0.2, -0.01]] * n}


def frame(t: float = 0.0, hands: list | None = None) -> dict:
    return {"t": t, "hands": [hand()] if hands is None else hands}


def body(frames: list | None = None, **extra) -> dict:
    rec = {"format": "friday-gesture-recording", "version": 1, "frames": [frame(1000.0), frame(1033.3)] if frames is None else frames}
    return {"scenario": "A", "steps": [{"label": "one", "startMs": 0, "endMs": 33}], "recording": rec, **extra}


def rec_dir(tmp_path: Path) -> Path:
    return tmp_path / "friday-data" / "recordings"


def test_valid_upload_is_stored(tmp_path):
    r = client.post("/api/recordings", json=body(note="hi"))
    assert r.status_code == 200
    j = r.json()
    assert j["ok"] is True and j["frames"] == 2 and j["name"].startswith("A-") and j["name"].endswith(".json")
    saved = json.loads((rec_dir(tmp_path) / j["name"]).read_text())
    assert saved["scenario"] == "A" and saved["note"] == "hi" and len(saved["frames"]) == 2
    assert saved["steps"] == [{"label": "one", "startMs": 0.0, "endMs": 33.0}]
    assert j["bytes"] == (rec_dir(tmp_path) / j["name"]).stat().st_size


def test_no_tmp_file_left(tmp_path):
    client.post("/api/recordings", json=body())
    assert [p.name for p in rec_dir(tmp_path).iterdir() if "tmp" in p.name] == []


def test_wrong_format_and_version():
    b = body()
    b["recording"]["format"] = "other"
    assert client.post("/api/recordings", json=b).status_code == 400
    b = body()
    b["recording"]["version"] = 2
    assert client.post("/api/recordings", json=b).status_code == 400


def test_oversize_is_413(tmp_path):
    big = json.dumps({**body(), "note": "x" * (2 * 1024 * 1024 + 10)})
    r = client.post("/api/recordings", content=big, headers={"content-type": "application/json"})
    assert r.status_code == 413
    assert not rec_dir(tmp_path).exists()


def test_oversize_without_content_length_is_413():
    def chunks():
        for _ in range(3):
            yield b"x" * (1024 * 1024)

    assert client.post("/api/recordings", content=chunks()).status_code == 413


def test_too_many_frames():
    assert client.post("/api/recordings", json=body([frame(i) for i in range(1201)])).status_code == 400
    assert client.post("/api/recordings", json=body([frame(i, []) for i in range(1200)])).status_code == 200


def test_nan_and_out_of_range_rejected():
    raw = json.dumps(body()).replace("0.2", "NaN", 1)
    r = client.post("/api/recordings", content=raw, headers={"content-type": "application/json"})
    assert r.status_code == 400
    b = body([frame(0, [hand()])])
    b["recording"]["frames"][0]["hands"][0]["landmarks"][3] = [10.0, 0, 0]
    assert client.post("/api/recordings", json=b).status_code == 400


def test_wrong_landmark_count_and_hand_count():
    assert client.post("/api/recordings", json=body([frame(0, [hand(22)])])).status_code == 400
    assert client.post("/api/recordings", json=body([frame(0, [hand(20)])])).status_code == 400
    assert client.post("/api/recordings", json=body([frame(0, [hand(), hand(), hand()])])).status_code == 400
    assert client.post("/api/recordings", json=body([frame(0, [hand(handedness="x" * 13)])])).status_code == 400


def test_extra_keys_are_dropped(tmp_path):
    b = body([{"t": 1, "image": "data:image/png;base64,AAAA", "hands": [{**hand(), "text": "secret"}]}], extra="no")
    b["recording"]["blob"] = "zzz"
    name = client.post("/api/recordings", json=b).json()["name"]
    text = (rec_dir(tmp_path) / name).read_text()
    for leaked in ("image", "secret", "zzz", "extra"):
        assert leaked not in text


@pytest.mark.parametrize("scenario", ["../x", "a.b", "x" * 25, "", "a/b", "a b", 5])
def test_bad_scenario_name(scenario):
    b = body()
    b["scenario"] = scenario
    assert client.post("/api/recordings", json=b).status_code == 400


def test_not_json_is_400():
    assert client.post("/api/recordings", content=b"{nope", headers={"content-type": "application/json"}).status_code == 400


def test_cap_of_60_files_deletes_oldest(tmp_path):
    folder = rec_dir(tmp_path)
    folder.mkdir(parents=True)
    for i in range(65):
        (folder / f"old-{i:03d}.json").write_text("{}")
    name = client.post("/api/recordings", json=body()).json()["name"]
    names = sorted(p.name for p in folder.iterdir())
    assert len(names) == 60 and name in names and "old-000.json" not in names


def test_foreign_origin_refused(tmp_path):
    r = client.post("/api/recordings", json=body(), headers={"origin": "https://evil.example"})
    assert r.status_code == 403
    assert not rec_dir(tmp_path).exists()


def test_same_origin_allowed():
    r = client.post("/api/recordings", json=body(), headers={"origin": "http://testserver"})
    assert r.status_code == 200


def test_listing_newest_20_without_content(tmp_path):
    assert client.get("/api/recordings").json() == {"recordings": []}
    folder = rec_dir(tmp_path)
    folder.mkdir(parents=True)
    for i in range(25):
        (folder / f"B-{i:03d}.json").write_text("{}")
    items = client.get("/api/recordings").json()["recordings"]
    assert len(items) == 20 and set(items[0]) == {"name", "bytes"}
