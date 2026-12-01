# backend/tests/test_furnish_ctx.py
import pytest

from app.model3d.packs.building.furnish_ctx import door_zone, room_contexts, window_zone
from app.model3d.packs.building.furnish_geom import in_room, overlap
from app.model3d.packs.building.spec import normalize


def storey(rooms, openings=()):
    return normalize({"storeys": [{"name": "G", "rooms": rooms, "openings": list(openings)}]})["storeys"][0]


RECT = [{"id": "r", "name": "Room", "rect": [0, 0, 3, 4]}]


def test_rectangle_edges_and_normals():
    (room,) = room_contexts(storey(RECT))
    assert room.id == "r" and room.height == 2.7 and room.area == pytest.approx(12)
    assert len(room.edges) == 4
    for e in room.edges:
        mid = [(e.a[0] + e.b[0]) / 2 + e.n[0] * 0.3, (e.a[1] + e.b[1]) / 2 + e.n[1] * 0.3]
        assert 0 < mid[0] < 3 and 0 < mid[1] < 4
        assert e.half_t == pytest.approx(0.1)
    assert in_room([1.5, 2], room) and not in_room([0.05, 2], room)


def test_door_and_window_on_a_rectangle():
    ops = [{"room": "r", "side": "s", "kind": "door", "offset": 1.0}, {"room": "r", "side": "n", "kind": "window", "offset": 1.0}]
    (room,) = room_contexts(storey(RECT, ops))
    door, window = room.doors()[0], next(o for o in room.openings if o.kind == "window")
    assert door.centre == pytest.approx([1.55, 4.0])  # the south edge runs east to west and door.n == pytest.approx([0, -1])
    assert window.centre == pytest.approx([1.6, 0.0]) and window.width == 1.2 and window.sill == 0.9
    zone = door_zone(door)
    ys = [p[1] for p in zone]
    assert min(ys) == pytest.approx(3.1) and max(ys) == pytest.approx(4.0)
    assert min(p[0] for p in zone) == pytest.approx(1.1 - 0.05) and max(p[0] for p in zone) == pytest.approx(2.0 + 0.05)
    assert not overlap(door_zone(door), window_zone(window))
    assert in_room(window_zone(window)[2], room, slack=0.2)


def test_shared_door_belongs_to_both_rooms():
    rooms = [{"id": "a", "name": "A", "rect": [0, 0, 3, 4]}, {"id": "b", "name": "B", "rect": [3, 0, 3, 4]}]
    ra, rb = room_contexts(storey(rooms, [{"room": "a", "side": "e", "kind": "door", "offset": 1.0}]))
    assert len(ra.doors()) == 1 and len(rb.doors()) == 1
    assert ra.doors()[0].n == pytest.approx([-1, 0]) and rb.doors()[0].n == pytest.approx([1, 0])


def test_l_shaped_room_merges_collinear_edges_and_has_one_reflex_corner():
    poly = [[0, 0], [4, 0], [4, 2], [2, 2], [2, 4], [0, 4]]
    (room,) = room_contexts(storey([{"id": "l", "name": "L", "polygon": poly}]))
    assert len(room.edges) == 6 and room.area == pytest.approx(12)
    for e in room.edges:
        probe = [(e.a[0] + e.b[0]) / 2 + e.n[0] * 0.3, (e.a[1] + e.b[1]) / 2 + e.n[1] * 0.3]
        assert in_room(probe, room, slack=0.2)
    assert not in_room([3, 3], room)
