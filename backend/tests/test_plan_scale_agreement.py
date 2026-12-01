# backend/tests/test_plan_scale_agreement.py
"""Scale from agreeing dimensions: every printed dimension and room size is a candidate, the largest cluster wins."""

from app.imaging.plan_check.scale_agreement import Candidate, agree


def lines(*ratios: float) -> list[Candidate]:
    return [Candidate("line", f"L{n}", r, 100.0) for n, r in enumerate(ratios, 1)]


def labels(*ratios: float) -> list[Candidate]:
    return [Candidate("label", f"R{n}", r, 0.0) for n, r in enumerate(ratios, 1)]


def test_all_candidates_agree():
    got = agree(lines(0.0100, 0.0102) + labels(0.0099))
    assert got and abs(got.scale - 0.0100) < 1e-9 and got.fraction == 1.0 and not got.outliers and not got.low


def test_one_outlier_is_reported_and_dropped():
    got = agree(lines(0.0100, 0.0101, 0.0150) + labels(0.0099))
    assert got and abs(got.scale - 0.0100) < 1e-9 and got.fraction == 0.75 and not got.low
    assert [c.name for c in got.outliers] == ["L3"]


def test_two_clusters_the_larger_wins_and_a_tie_goes_to_the_printed_room_sizes():
    got = agree(lines(0.01, 0.0101, 0.0102) + labels(0.02, 0.0201))
    assert got and abs(got.scale - 0.0101) < 1e-9 and got.fraction == 0.6 and not got.low
    tie = agree(lines(0.01, 0.0101) + labels(0.02, 0.0201))
    assert tie and abs(tie.scale - 0.02005) < 1e-9 and tie.fraction == 0.5 and not tie.low
    split = agree(lines(0.01, 0.0101, 0.015) + labels(0.02, 0.0201))
    assert split and abs(split.scale - 0.02005) < 1e-9 and split.fraction == 0.4 and split.low


def test_a_single_candidate_is_used_but_flagged_low():
    got = agree(lines(0.0123))
    assert got and got.scale == 0.0123 and got.low and got.fraction == 1.0


def test_no_candidate_means_no_scale():
    assert agree([]) is None


def test_the_tolerance_is_eight_percent():
    assert agree(lines(0.0100, 0.01079)).fraction == 1.0  # type: ignore[union-attr]
    assert agree(lines(0.0100, 0.0109)).fraction == 0.5  # type: ignore[union-attr]


def test_merge_notes_scale_agreement_and_low_confidence():
    from app.imaging.spec_merge import merge_to_spec
    from tests.test_spec_polygons import box, labelled, planned

    rooms = [labelled("A", box(0, 0, 200, 200), 4.0, 4.0), labelled("B", box(200, 0, 600, 200), 4.0, 4.0)]
    _, notes = merge_to_spec(planned(rooms))  # lines say 0.01 and 0.015, rooms say 0.02 and 0.01: nothing agrees well
    text = " | ".join(notes["layout"])
    assert "scale_agreement" in text and "scale_confidence: low" in text
