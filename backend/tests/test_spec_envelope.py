# backend/tests/test_spec_envelope.py
"""One envelope: near vertices and parallel edges merge, small gaps close, large gaps and overlaps are reported."""

from app.imaging.spec_envelope import envelope
from app.model3d.packs.building.geom import area


def sq(x0: float, y0: float, x1: float, y1: float) -> list[list[float]]:
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


NAMES = ["A", "B", "C"]


def test_two_rooms_with_a_12_cm_gap_become_touching():
    polys, gaps, overlaps = envelope([sq(0, 0, 4, 3), sq(4.12, 0, 8, 3)], NAMES)
    assert polys[0][1][0] == polys[1][0][0] and polys[0][2][0] == polys[1][3][0]  # the same wall, shared corners
    assert gaps == [] and overlaps == []
    assert 4.0 <= polys[0][1][0] <= 4.12  # the wall moved by less than the gap


def test_a_30_cm_gap_closes_but_a_80_cm_gap_is_reported_not_closed():
    polys, gaps, _ = envelope([sq(0, 0, 4, 3), sq(4.3, 0, 8, 3)], NAMES)
    assert gaps == [] and polys[0][1][0] == polys[1][0][0]
    polys, gaps, _ = envelope([sq(0, 0, 4, 3), sq(4.8, 0, 8, 3)], NAMES)
    assert polys[0][1][0] == 4 and polys[1][0][0] == 4.8
    assert gaps == [{"rooms": ["A", "B"], "gap_m": 0.8}]


def test_rooms_overlapping_by_more_than_03_m2_are_reported():
    polys, gaps, overlaps = envelope([sq(0, 0, 4, 3), sq(3, 0, 7, 3)], NAMES)
    assert overlaps == [{"rooms": ["A", "B"], "area_m2": 3.0}] and gaps == []
    assert area(polys[0]) == 12


def test_a_thin_wall_overlap_is_merged_into_one_wall():
    polys, _, overlaps = envelope([sq(0, 0, 4, 3), sq(3.9, 0, 8, 3)], NAMES)
    assert polys[0][1][0] == polys[1][0][0] and overlaps == []


def test_a_wall_flush_with_the_neighbour_within_15_cm_is_aligned():
    polys, _, _ = envelope([sq(0, 0, 4, 3), sq(4, 0.1, 8, 3.1)], NAMES)  # B's north wall 0.1 m lower than A's
    assert polys[0][0][1] == polys[1][0][1]


def test_rooms_far_apart_or_edges_that_do_not_face_are_left_alone():
    a, b = sq(0, 0, 4, 3), sq(4.2, 3.5, 8, 6)  # no common stretch of wall
    polys, gaps, _ = envelope([a, b], NAMES)
    assert polys == [a, b] and gaps == []


def test_a_room_in_between_hides_a_gap():
    polys, gaps, _ = envelope([sq(0, 0, 3, 3), sq(3.5, 0, 5.5, 3), sq(6.0, 0, 9, 3)], NAMES)
    assert all(g["rooms"] != ["A", "C"] for g in gaps)
