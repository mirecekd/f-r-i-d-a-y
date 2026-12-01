# backend/tests/test_furnish.py
import copy

import pytest

from app.model3d.packs.building.build import building_from_spec
from app.model3d.packs.building.furnish import furnish_spec, furnish_storey
from app.model3d.packs.building.furnish_ctx import door_zone, room_contexts
from app.model3d.packs.building.furnish_geom import box, in_room, overlap, quad_fits
from app.model3d.packs.building.spec import normalize

OPENINGS = [{"room": "r", "side": "s", "kind": "door", "offset": 1.0}, {"room": "r", "side": "n", "kind": "window", "offset": 1.0}]


def spec_for(name, rect=(0, 0, 3, 4), openings=OPENINGS, furniture=()):
    return {"storeys": [{"name": "G", "rooms": [{"id": "r", "name": name, "rect": list(rect)}], "openings": list(openings),
                         "furniture": list(furniture)}]}


def names(spec):
    return [i["name"] for i in furnish_spec(spec)[1].items]


@pytest.mark.parametrize("name,expected", [
    ("Kitchen", {"fridge", "sink", "hob", "dining_table"}), ("Living room", {"sofa", "cabinet", "coffee_table"}),
    ("Bedroom", {"bed", "bedside_table", "wardrobe"}), ("Bathroom", {"bath", "washbasin", "toilet", "washing_machine"}),
    ("WC", {"toilet", "washbasin"}), ("Hallway", {"coat_rack", "shoe_shelf"}), ("Pantry", {"shelf"}),
])
def test_programme_on_a_3_by_4_room(name, expected):
    assert expected <= set(names(spec_for(name)))


@pytest.mark.parametrize("name", ["Garage", "Stairs", "Unknown thing"])
def test_nothing_for_garage_stairs_and_unknown_rooms(name):
    spec, res = furnish_spec(spec_for(name))
    assert res.items == [] and res.skipped == [] and spec["storeys"][0]["furniture"] == []


@pytest.mark.parametrize("name", ["Kitchen", "Living room", "Bedroom", "Bathroom", "WC", "Hallway", "Pantry"])
def test_items_stay_inside_and_never_overlap_or_block_the_door(name):
    spec, res = furnish_spec(spec_for(name))
    (room,) = room_contexts(normalize(spec)["storeys"][0])
    quads = [box(i["pos"], i["size"][0], i["size"][1], i["rot"]) for i in res.items]
    assert quads and all(quad_fits(q, room) for q in quads)
    assert not any(overlap(a, b) for n, a in enumerate(quads) for b in quads[n + 1:])
    zone = door_zone(room.doors()[0])
    assert not any(overlap(q, zone) for q in quads)
    assert all(in_room(c, room) for q in quads for c in q)


def test_item_format_builds_into_parts():
    spec, res = furnish_spec(spec_for("Bedroom"))
    keys = {"room", "kind", "name", "pos", "rot", "size", "color"}
    assert all(set(i) == keys and i["room"] == "r" for i in res.items)
    parts = building_from_spec(spec)
    assert sum(1 for p in parts if p.get("props", {}).get("furniture") == "bed" and "furn" in p["id"]) >= 1


def test_item_that_does_not_fit_is_skipped():
    spec, res = furnish_spec(spec_for("Bedroom", rect=(0, 0, 1.3, 2.2), openings=[{"room": "r", "side": "s", "kind": "door", "offset": 0.2}]))
    assert {"room": "r", "item": "bed", "reason": "does not fit"} in res.skipped
    assert "bed" not in [i["name"] for i in res.items]


def test_walking_path_is_kept():
    # A bed across a 2.0 m wide room leaves less than a path width on one side; the door side must stay passable.
    spec, res = furnish_spec(spec_for("Bedroom", rect=(0, 0, 2.4, 3.0), openings=[{"room": "r", "side": "s", "kind": "door", "offset": 0.7}]))
    (room,) = room_contexts(normalize(spec)["storeys"][0])
    from app.model3d.packs.building.furnish_path import PathCheck
    assert PathCheck(room).clear([box(i["pos"], i["size"][0], i["size"][1], i["rot"]) for i in res.items])


def test_deterministic():
    assert furnish_spec(spec_for("Kitchen"))[1].items == furnish_spec(copy.deepcopy(spec_for("Kitchen")))[1].items


def test_idempotent_and_replace():
    first, res = furnish_spec(spec_for("Bedroom"))
    assert res.items
    again, res2 = furnish_spec(first)
    assert res2.items == [] and again["storeys"][0]["furniture"] == first["storeys"][0]["furniture"]
    replaced, res3 = furnish_spec(first, replace=True)
    assert res3.items == res.items and replaced["storeys"][0]["furniture"] == res.items


def test_existing_furniture_in_other_rooms_is_not_touched_by_replace():
    spec = spec_for("Bedroom", furniture=[{"kind": "table", "pos": [1, 1]}])
    out, res = furnish_spec(spec, replace=True)
    assert {"kind": "table", "pos": [1, 1]} in out["storeys"][0]["furniture"] and res.items


def test_rooms_filter_and_input_is_not_changed():
    spec = {"storeys": [{"name": "G", "rooms": [{"id": "a", "name": "Kitchen", "rect": [0, 0, 3, 4]}, {"id": "b", "name": "Bedroom", "rect": [3, 0, 3, 4]}],
                         "openings": [{"room": "a", "side": "s", "kind": "door", "offset": 1}, {"room": "b", "side": "s", "kind": "door", "offset": 1}]}]}
    before = copy.deepcopy(spec)
    res = furnish_storey(normalize(spec)["storeys"][0], rooms=["Bedroom"])
    assert set(res.per_room) == {"b"} and spec == before


def test_l_shaped_room_is_furnished_inside_the_polygon():
    poly = [[0, 0], [5, 0], [5, 2.5], [2.5, 2.5], [2.5, 5], [0, 5]]
    spec = {"storeys": [{"name": "G", "rooms": [{"id": "r", "name": "Living room", "polygon": poly}],
                         "openings": [{"room": "r", "edge": 5, "kind": "door", "offset": 1}]}]}
    new, res = furnish_spec(spec)
    (room,) = room_contexts(new["storeys"][0])
    assert {i["name"] for i in res.items} >= {"sofa"} and all(
        quad_fits(box(i["pos"], i["size"][0], i["size"][1], i["rot"]), room) for i in res.items)
