# backend/tests/test_spec_polygons.py
"""Room outlines from the plan: parsing, scale from dimension lines, snapping, polygon rooms, fallback to the stacking path."""

import json

from app.imaging import house_parse
from app.imaging import spec_geometry as geo
from app.imaging.plan_polygons import parse_polygon, parse_printed_dims
from app.imaging.spec_merge import merge_to_spec
from app.imaging.spec_scale import scale_from_dims
from app.model3d.packs.building import building_from_spec
from tests.imaging_helpers import analysis, room

SIZE = (1000, 1000)


def box(x0: int, y0: int, x1: int, y1: int) -> list[list[int]]:
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


# 100 image units = 1 m (a 11400 mm line spans 114 units... scaled below via dimension lines)
L_SHAPE = [[0, 0], [600, 0], [600, 300], [400, 300], [400, 600], [0, 600]]
DIMS = [
    {"value_mm": 6000, "p1": [0, 700], "p2": [600, 700]},  # 0.01 m per unit
    {"value_mm": 6000, "p1": [0, 750], "p2": [600, 750]},
    {"value_mm": 9000, "p1": [0, 800], "p2": [600, 800]},
]  # outlier: 0.015 m per unit


def planned(rooms, dims=DIMS, **kw):
    a = analysis(rooms)
    a.update({"image_size": SIZE, "printed_dims": dims, **kw})
    return a


def r(name, number, poly, **kw):
    """A room with an outline and an estimated size (no printed size: it must not vote on the scale)."""
    return room(name, number=number, polygon=poly, **{"dimension_source": "estimate", **kw})


def test_parse_polygon_and_dims_are_bounded_and_clamped():
    assert parse_polygon([[0, 0], [1200, 5.4], [3, 4]]) == [[0, 0], [1000, 5], [3, 4]]
    assert (
        parse_polygon([[0, 0], [1, 1]]) is None
        and parse_polygon([[0, 0]] * 25) is None
        and parse_polygon([[0, "a"], [1, 1], [2, 2]]) is None
    )
    got = parse_printed_dims(
        [{"value_mm": 11400, "p1": [0, 1], "p2": [500, 1]}, {"value_mm": 5, "p1": [0, 1], "p2": [9, 1]}, "x"]
        + [DIMS[0]] * 9
    )
    assert len(got) == 6 and got[0]["value_mm"] == 11400


def test_parse_house_keeps_number_polygon_and_printed_dims():
    raw = {
        "storeys": [{"name": "G", "rooms": [{"name": "Hall", "number": "100", "polygon": box(0, 0, 100, 100)}]}],
        "printed_dims": [DIMS[0]],
    }
    got = house_parse.parse_house(json.dumps(raw))
    assert got["storeys"][0]["rooms"][0]["number"] == "100" and got["storeys"][0]["rooms"][0]["polygon"] == box(
        0, 0, 100, 100
    )
    assert got["printed_dims"] == [DIMS[0]]


def test_scale_is_the_median_of_agreeing_lines_and_an_outlier_is_dropped():
    scale, n = scale_from_dims(DIMS, SIZE) or (0, 0)
    assert n == 2 and abs(scale - 0.01) < 1e-9
    assert scale_from_dims([], SIZE) is None
    assert (
        scale_from_dims([{"value_mm": 1000, "p1": [0, 0], "p2": [1, 0]}], SIZE) is None
    )  # a 1 px line is no measurement


def test_l_shaped_room_becomes_a_polygon_and_a_rectangle_stays_a_rect():
    a = planned([r("Living", "105", L_SHAPE), r("Garage", "109", box(0, 600, 400, 900))])
    spec, notes = merge_to_spec(a)
    rooms = {x["id"]: x for x in spec["storeys"][0]["rooms"]}
    assert len(rooms["105-living"]["polygon"]) == 6 and "rect" not in rooms["105-living"]
    assert rooms["109-garage"]["rect"] == [0.0, 6.0, 4.0, 3.0]
    assert any(n.startswith("Layout from room outlines") and "2 printed dimension" in n for n in notes["layout"])
    parts = building_from_spec(spec)
    assert parts and not any("stacked" in n for n in notes["layout"])


def test_garage_stays_below_the_entrance_instead_of_beside_it():
    a = planned([r("Entrance", "100", box(0, 0, 300, 300)), r("Garage", "109", box(0, 300, 300, 600))])
    spec, _ = merge_to_spec(a)
    rooms = {x["id"]: x["rect"] for x in spec["storeys"][0]["rooms"]}
    assert rooms["109-garage"][0] == rooms["100-entrance"][0] and rooms["109-garage"][1] == 3.0


def test_neighbouring_corners_within_15_cm_are_shared():
    a = [[0.0, 0.0], [4.0, 0.0], [4.0, 3.0], [0.0, 3.0]]
    b = [[4.1, 0.05], [8.0, 0.0], [8.0, 3.0], [4.08, 3.1]]
    snapped = geo.snap_shared([a, b])
    assert snapped[1][0] == snapped[0][1] and snapped[1][3] == snapped[0][2]
    far = geo.snap_shared([a, [[4.5, 0.0], [8.0, 0.0], [8.0, 3.0], [4.5, 3.0]]])
    assert far[1][0] == [4.5, 0.0]


def test_a_corner_near_another_rooms_wall_is_moved_onto_it():
    a = [[0.0, 0.0], [4.0, 0.0], [4.0, 3.0], [0.0, 3.0]]
    b = [[4.1, 1.0], [8.0, 1.0], [8.0, 3.0], [4.1, 3.0]]
    snapped = geo.snap_shared([a, b])
    assert snapped[1][0][0] == 4.0 and snapped[1][3][0] == 4.0


def test_self_intersecting_and_tiny_outlines_fall_back_with_a_note():
    bow = [[0, 0], [400, 400], [400, 0], [0, 400]]
    spec, notes = merge_to_spec(planned([r("Bow", "1", bow), r("Ok", "2", box(500, 0, 900, 400))]))
    assert all("rect" in x for x in spec["storeys"][0]["rooms"])
    assert any("crosses itself" in n for n in notes["layout"]) and any("old path" in n for n in notes["layout"])
    spec, notes = merge_to_spec(planned([r("Tiny", "1", box(0, 0, 30, 30))]))
    assert any("area below" in n for n in notes["layout"])


def test_missing_polygon_or_scale_uses_the_old_path_with_a_note():
    spec, notes = merge_to_spec(planned([r("A", "1", box(0, 0, 300, 300)), room("B")]))
    assert any("no outline for B" in n for n in notes["layout"])
    unsized = r("A", "1", box(0, 0, 300, 300), width_m=None, depth_m=None)
    spec, notes = merge_to_spec(planned([unsized], dims=[]))
    assert any("no scale" in n for n in notes["layout"])
    assert spec["storeys"][0]["rooms"][0]["rect"][2:] == [3.5, 4.0]  # the default room size of the old path
    spec, notes = merge_to_spec(planned([r("A", "1", box(0, 0, 500, 300), width_m=5.0, depth_m=3.0)], dims=[]))
    assert any("stated room sizes" in n for n in notes["layout"]) and spec["storeys"][0]["rooms"][0]["rect"][2:] == [
        5.0,
        3.0,
    ]


def test_scale_falls_back_to_the_printed_outer_size():
    a = planned([r("A", "1", box(0, 0, 500, 300))], dims=[], printed_outer=(10.0, 6.0))
    spec, notes = merge_to_spec(a)
    assert spec["storeys"][0]["rooms"][0]["rect"][2:] == [10.0, 6.0]
    assert any("printed outer size" in n for n in notes["layout"])


def test_analyses_without_outlines_keep_the_old_behaviour():
    spec, notes = merge_to_spec(analysis())
    assert spec["storeys"][0]["rooms"][0]["rect"] == [0, 0, 5.0, 4.0] and notes["layout"] == []


def test_opening_on_a_polygon_room_uses_the_edge_facing_that_side():
    a = planned(
        [
            r(
                "Living",
                "105",
                L_SHAPE,
                windows=[{"wall": "n", "offset_m": 1.0, "width_m": 1.2}],
                doors=[{"wall": "w", "offset_m": 1.0, "width_m": 0.9}],
            )
        ]
    )
    spec, _ = merge_to_spec(a)
    ops = {o["kind"]: o for o in spec["storeys"][0]["openings"]}
    assert ops["window"]["edge"] == 0 and ops["door"]["edge"] == 5
    assert building_from_spec(spec)


def labelled(name, poly, w, d):
    return r(name, "1", poly, width_m=w, depth_m=d, dimension_source="label", dimension_confidence=1.0)


def test_dimension_lines_that_contradict_the_printed_room_sizes_lose():
    # the lines say 0.01 m per unit, the rooms printed inside say 0.02 m per unit (a 4 m room drawn 200 units wide)
    rooms = [labelled("A", box(0, 0, 200, 200), 4.0, 4.0), labelled("B", box(200, 0, 350, 200), 3.0, 4.0)]
    spec, notes = merge_to_spec(planned(rooms))
    xs = [
        p[0]
        for x in spec["storeys"][0]["rooms"]
        for p in ([[x["rect"][0], 0], [x["rect"][0] + x["rect"][2], 0]] if "rect" in x else x["polygon"])
    ]
    assert abs(max(xs) - 7.0) < 0.01  # 350 units at 0.02 m
    assert any("contradict the sizes printed" in n for n in notes["layout"])


def test_dimension_lines_stay_when_the_printed_room_sizes_agree():
    rooms = [labelled("A", box(0, 0, 400, 400), 4.0, 4.0), labelled("B", box(400, 0, 700, 400), 3.0, 4.0)]
    spec, notes = merge_to_spec(planned(rooms))
    assert not any("contradict" in n for n in notes["layout"])
    assert any("printed dimension line" in n for n in notes["layout"])


def test_gaps_and_overlaps_between_outlines_are_noted_and_small_gaps_closed():
    rooms = [r("A", "1", box(0, 0, 400, 400)), r("B", "2", box(412, 0, 800, 400)), r("C", "3", box(0, 480, 400, 800))]
    spec, notes = merge_to_spec(planned(rooms))
    xs = {x["id"]: x["rect"] for x in spec["storeys"][0]["rooms"]}
    assert xs["1-a"][0] + xs["1-a"][2] == xs["2-b"][0]  # the 12 cm gap closed
    assert any("Gap of 0.8 m between A and C" in n for n in notes["layout"])
