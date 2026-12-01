# backend/tests/test_scene_move.py
"""scene_move: a mouse drag or hand grab stores the final position on the server, journaled as one undo step."""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import main
from app.scene import SceneStore
from app.scene_move import check_move, handle_scene_move
from app.undo.scene_journal import snapshot


def run(coro):
    return asyncio.run(coro)


def make_scene() -> SceneStore:
    s = SceneStore()
    s.apply([
        {"op": "add", "obj": {"id": "a", "kind": "box", "pos": [0, 0, 0]}},
        {"op": "add", "obj": {"id": "b", "kind": "box", "pos": [1, 0, 0]}},
        {"op": "add", "obj": {"id": "kid", "kind": "box", "parent": "a"}},
        {"op": "add", "obj": {"id": "ln", "kind": "link", "from": "a", "to": "b"}},
        {"op": "add", "obj": {"id": "ws:ring", "kind": "box"}},
    ])
    return s


class FakeUndo:
    def __init__(self) -> None:
        self.records: list[tuple[dict, dict]] = []

    def record(self, before, after) -> None:
        self.records.append((before, after))


def fake_agent(scene: SceneStore) -> SimpleNamespace:
    return SimpleNamespace(vision=SimpleNamespace(ctx=SimpleNamespace(scene=scene)), undo=FakeUndo())


def send(scene: SceneStore, msg: dict) -> tuple[list[dict], SimpleNamespace]:
    out: list[dict] = []

    async def emit(m):
        out.append(m)

    agent = fake_agent(scene)
    run(handle_scene_move(emit, agent, msg))
    return out, agent


def test_valid_move_updates_store_silently_and_journals_once():
    scene = make_scene()
    out, agent = send(scene, {"t": "scene_move", "id": "a", "pos": [1.23456, 2, -3]})
    assert out == []
    assert next(o for o in scene.objects() if o["id"] == "a")["pos"] == [1.235, 2.0, -3.0]
    assert len(agent.undo.records) == 1
    before, after = agent.undo.records[0]
    assert before["a"]["pos"] == [0, 0, 0] and after["a"]["pos"] == [1.235, 2.0, -3.0]


@pytest.mark.parametrize("msg", [
    {"id": "nope", "pos": [0, 0, 0]},
    {"id": "", "pos": [0, 0, 0]},
    {"id": 5, "pos": [0, 0, 0]},
    {"id": "a", "pos": [0, 0]},
    {"id": "a", "pos": "x"},
    {"id": "a", "pos": [0, 0, "1"]},
    {"id": "a", "pos": [0, True, 0]},
    {"id": "a", "pos": [float("nan"), 0, 0]},
    {"id": "a", "pos": [float("inf"), 0, 0]},
    {"id": "a", "pos": [1000, 0, 0]},
    {"id": "a", "pos": [0, -1e9, 0]},
    {"id": "ws:ring", "pos": [0, 0, 0]},
    {"id": "ln", "pos": [0, 0, 0]},
    {"id": "kid", "pos": [0, 0, 0]},
])
def test_bad_requests_reply_error_and_change_nothing(msg):
    scene = make_scene()
    before = snapshot(scene)
    out, agent = send(scene, {"t": "scene_move", **msg})
    assert len(out) == 1 and out[0]["t"] == "error" and out[0]["message"].startswith("scene_move:")
    assert snapshot(scene) == before and agent.undo.records == []


def test_check_move_rounds_to_three_decimals():
    assert check_move(make_scene(), {"id": "b", "pos": [0.00049, 999.9994, -0.5]}) == ("b", [0.0, 999.999, -0.5])


def test_many_moves_stay_cheap():
    scene = make_scene()
    for i in range(300):
        send(scene, {"t": "scene_move", "id": "b", "pos": [i / 10, 0, 0]})
    assert next(o for o in scene.objects() if o["id"] == "b")["pos"] == [29.9, 0.0, 0.0]


def test_move_over_websocket_is_remembered_and_undone(monkeypatch):
    main.scene.apply([{"op": "clear"}, {"op": "add", "obj": {"id": "m1", "kind": "box", "pos": [0, 0, 0]}}])
    try:
        client = TestClient(main.app)
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"t": "scene_move", "id": "m1", "pos": [4, 5, 6]})
            ws.send_json({"t": "scene_move", "id": "ws:x", "pos": [0, 0, 0]})
            seen = []
            while True:
                m = ws.receive_json()
                seen.append(m)
                if m["t"] == "error":
                    break
            assert "workshop" in m["message"]
            assert next(o for o in main.scene.objects() if o["id"] == "m1")["pos"] == [4.0, 5.0, 6.0]
            ws.send_json({"t": "undo"})
            while True:
                m = ws.receive_json()
                if m["t"] == "notice":
                    break
            assert "moved m1" in m["text"]
            assert next(o for o in main.scene.objects() if o["id"] == "m1")["pos"] == [0, 0, 0]
        with client.websocket_connect("/ws") as ws2:
            replay = next(m for m in (ws2.receive_json() for _ in range(5)) if m["t"] == "scene_full")
            assert [o["pos"] for o in replay["objects"] if o["id"] == "m1"] == [[0, 0, 0]]
    finally:
        main.scene.apply([{"op": "clear"}])
