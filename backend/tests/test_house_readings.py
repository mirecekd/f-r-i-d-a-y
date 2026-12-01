# backend/tests/test_house_readings.py
"""Two readings of one plan are merged by room number: averaged, larger kept, single readings kept and flagged."""

import asyncio

import pytest

from app.imaging import house
from app.imaging.house_readings import merge_readings, read_twice
from app.imaging.spec_merge import merge_to_spec
from tests.imaging_helpers import analysis, room


def box(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def reading(*rooms, **kw):
    a = analysis([room(n, number=num, polygon=p) for n, num, p in rooms])
    a.update({"image_size": (1000, 1000), **kw})
    return a


def rooms_of(a):
    return {r["number"]: r for r in a["storeys"][0]["rooms"]}


def test_rooms_in_both_readings_are_averaged_vertex_wise():
    a = reading(("Hall", "100", box(0, 0, 100, 100)), ("Kitchen", "101", box(100, 0, 300, 100)))
    b = reading(("Hall", "100", box(10, 0, 110, 100)), ("Kitchen", "101", box(100, 0, 300, 120)))
    got, notes = merge_readings(a, b)
    assert rooms_of(got)["100"]["polygon"] == box(5, 0, 105, 100)
    assert rooms_of(got)["101"]["polygon"] == box(100, 0, 300, 110)
    assert not any("single_reading" in n for n in notes)


def test_the_start_vertex_of_a_ring_does_not_matter():
    a = reading(("Hall", "100", box(0, 0, 100, 100)))
    b = reading(("Hall", "100", box(0, 0, 100, 100)[2:] + box(0, 0, 100, 100)[:2]))
    assert rooms_of(merge_readings(a, b)[0])["100"]["polygon"] == box(0, 0, 100, 100)


def test_different_vertex_counts_keep_the_larger_area():
    big = [[0, 0], [200, 0], [200, 200], [0, 200]]
    ell = [[0, 0], [200, 0], [200, 100], [100, 100], [100, 200], [0, 200]]
    got, notes = merge_readings(reading(("Hall", "100", ell)), reading(("Hall", "100", big)))
    assert rooms_of(got)["100"]["polygon"] == big
    assert merge_readings(reading(("Hall", "100", big)), reading(("Hall", "100", ell)))[0]["storeys"][0]["rooms"][0]["polygon"] == big


def test_far_apart_readings_of_one_number_keep_the_larger_area():
    a = reading(("Hall", "100", box(0, 0, 100, 100)), ("Far", "101", box(900, 900, 1000, 1000)))
    b = reading(("Hall", "100", box(0, 0, 100, 100)), ("Far", "101", box(600, 600, 800, 800)))
    got, _ = merge_readings(a, b)
    assert rooms_of(got)["101"]["polygon"] == box(600, 600, 800, 800)


def test_a_room_in_one_reading_only_is_kept_and_flagged():
    a = reading(("Hall", "100", box(0, 0, 100, 100)), ("Garage", "109", box(0, 100, 100, 200)))
    b = reading(("Hall", "100", box(0, 0, 100, 100)), ("Pantry", "110", box(100, 0, 150, 50)))
    got, notes = merge_readings(a, b)
    assert set(rooms_of(got)) == {"100", "109", "110"}
    flagged = [n for n in notes if "single_reading" in n]
    assert len(flagged) == 2 and any("109" in n for n in flagged) and any("110" in n for n in flagged)


def test_rooms_without_a_number_are_matched_by_name():
    a = reading(("Hall", None, box(0, 0, 100, 100)))
    b = reading(("hall", None, box(0, 0, 100, 100)), ("Attic", None, box(0, 100, 100, 200)))
    got, notes = merge_readings(a, b)
    assert [r["name"] for r in got["storeys"][0]["rooms"]] == ["Hall", "Attic"] and len(notes) == 1


def test_missing_scale_data_of_the_first_reading_comes_from_the_second():
    a = reading(("Hall", "100", box(0, 0, 100, 100)), printed_dims=[])
    b = reading(("Hall", "100", box(0, 0, 100, 100)), printed_dims=[{"value_mm": 1000, "p1": [0, 0], "p2": [100, 0]}])
    assert merge_readings(a, b)[0]["printed_dims"] == b["printed_dims"]


def test_merge_to_spec_shows_the_reading_notes():
    a = reading(("Hall", "100", box(0, 0, 400, 400)), ("Garage", "109", box(0, 400, 400, 800)))
    b = reading(("Hall", "100", box(0, 0, 400, 400)))
    got, notes = merge_readings(a, b)
    got["reading_notes"] = notes
    _, out = merge_to_spec(got)
    assert any("single_reading" in n for n in out["layout"])


def patch_chat(monkeypatch, replies):
    async def fake_ask(system, content, model, parse):
        r = replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(house, "ask_json", fake_ask)


def test_two_readings_run_in_parallel_and_a_failing_second_falls_back_to_the_first(monkeypatch):
    a = reading(("Hall", "100", box(0, 0, 100, 100)))
    patch_chat(monkeypatch, [a, TimeoutError()])
    got, notes = asyncio.run(read_twice(house.ask_json, "p", [], "m", lambda t: {}))
    assert got is a and any("second reading of the plan failed" in n for n in notes)


def test_a_failing_first_reading_uses_the_second_and_two_failures_raise(monkeypatch):
    b = reading(("Hall", "100", box(0, 0, 100, 100)))
    patch_chat(monkeypatch, [TimeoutError(), b])
    got, notes = asyncio.run(read_twice(house.ask_json, "p", [], "m", lambda t: {}))
    assert got is b and notes
    patch_chat(monkeypatch, [TimeoutError(), OSError()])
    with pytest.raises(TimeoutError):
        asyncio.run(read_twice(house.ask_json, "p", [], "m", lambda t: {}))


def test_the_timeout_comes_from_the_environment(monkeypatch):
    monkeypatch.delenv("FRIDAY_PLAN_TIMEOUT_S", raising=False)
    assert house.timeout_s() == 150.0
    monkeypatch.setenv("FRIDAY_PLAN_TIMEOUT_S", "42")
    assert house.timeout_s() == 42.0
    monkeypatch.setenv("FRIDAY_PLAN_TIMEOUT_S", "soon")
    assert house.timeout_s() == 150.0
