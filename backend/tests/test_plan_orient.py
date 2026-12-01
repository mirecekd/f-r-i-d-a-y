# backend/tests/test_plan_orient.py
"""plan_orient: the rotation helper geometry, the canned orientation answer, failure fallback and the cached answer."""

import asyncio
import io
import json

import pytest
from PIL import Image, ImageDraw

from app.imaging import plan_orient, plan_orient_vote
from app.imaging.plan_orient_text import decide, local_axis, text_orientation_scores
from app.vision import store
from app.vision.parse import AnalysisParseError
from app.vision.upload import ingest


def run(coro):
    return asyncio.run(coro)


def plan_image(size=(300, 200)) -> bytes:
    """White canvas with numbers and dimension text; a red pixel block marks the top-left corner."""
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    d.text((60, 80), "105 Obyvaci pokoj", fill="black")
    d.text((120, 150), "11400", fill="black")
    d.rectangle([0, 0, 9, 9], fill=(255, 0, 0))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=95)
    return out.getvalue()


def rgb(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data)).convert("RGB")


def is_red(px) -> bool:
    return px[0] > 200 and px[1] < 80 and px[2] < 80


@pytest.mark.parametrize(("degrees", "size", "corner"), [
    (0, (300, 200), (3, 3)),
    (90, (200, 300), (196, 3)),  # clockwise: the top-left corner goes to the top-right
    (180, (300, 200), (296, 196)),
    (270, (200, 300), (3, 296)),  # the top-left corner goes to the bottom-left
])
def test_rotate_jpeg_geometry(degrees, size, corner):
    out = rgb(plan_orient.rotate_jpeg(plan_image(), degrees))
    assert out.size == size
    assert is_red(out.getpixel(corner))


def test_rotate_jpeg_rejects_other_angles():
    with pytest.raises(ValueError):
        plan_orient.rotate_jpeg(plan_image(), 45)


def test_parse_cell_maps_the_letter_to_the_rotation():
    assert plan_orient_vote.parse_cell('```json\n{"upright": "B", "confidence": 0.8}\n```') == {"degrees": 90, "confidence": 0.8}
    assert plan_orient_vote.parse_cell('{"upright": "d"}') == {"degrees": 270, "confidence": 0.0}
    for bad in ('{"upright": "E"}', '{"x": 1}', "{}"):
        with pytest.raises(AnalysisParseError):
            plan_orient_vote.parse_cell(bad)


def text_plan(turn: int = 0, size=(600, 400)) -> bytes:
    """An upright plan with many text lines, stored turned so that `turn` degrees clockwise make it upright again."""
    im = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(im)
    for n in range(14):
        d.text((30, 20 + n * 26), f"10{n} Obyvaci pokoj 11400 6600 vstupni hala", fill="black")
    upright = io.BytesIO()
    im.save(upright, "JPEG", quality=95)
    return plan_orient.rotate_jpeg(upright.getvalue(), (360 - turn) % 360)


async def stored_plan(turn: int = 0):
    return await ingest(text_plan(turn), "plan.jpg", "image/jpeg")


def canned(answer, calls):
    async def ask(system, content, model, parse):
        calls.append(model)
        if isinstance(answer, Exception):
            raise answer
        return parse(json.dumps({"upright": "ABCD"[(0, 90, 180, 270).index(answer)], "confidence": 0.9}))

    return ask


@pytest.mark.parametrize("turn", [90, 270])
def test_oriented_plan_rotates_the_analysis_copy_and_keeps_the_original(turn):
    async def go():
        meta = await stored_plan(turn)
        original = (store.uploads_dir() / f"{meta['id']}.{meta['ext']}").read_bytes()
        calls: list[str] = []
        got = await plan_orient.oriented_plan(meta["id"], "gemini-3-pro", canned(turn, calls))
        return meta, original, got, calls

    meta, original, got, calls = run(go())
    size = Image.open(io.BytesIO(store.analysis_jpeg(meta["id"]))).size
    assert got.degrees == turn and got.note and str(turn) in got.note
    assert rgb(got.jpeg).size == (size[1], size[0]) and calls == ["gemini-3-pro"] * plan_orient_vote.VOTES
    assert (store.uploads_dir() / f"{meta['id']}.{meta['ext']}").read_bytes() == original


def test_zero_degrees_returns_the_copy_without_a_note():
    async def go():
        meta = await stored_plan()
        return meta, await plan_orient.oriented_plan(meta["id"], "m", canned(0, []))

    meta, got = run(go())
    assert got.degrees == 0 and got.note is None and got.jpeg == store.analysis_jpeg(meta["id"])


def test_failed_call_means_zero_degrees_with_a_note_and_is_not_remembered():
    from app.agent.llm import LlmError

    async def go():
        meta = await stored_plan(90)
        calls: list[str] = []
        first = await plan_orient.oriented_plan(meta["id"], "m", canned(LlmError("down"), calls))
        second = await plan_orient.oriented_plan(meta["id"], "m", canned(90, calls))
        return first, second, calls

    first, second, calls = run(go())
    assert first.degrees == 90 and first.record["how"] == "local ink axis only" and "failed" in (first.note or "")
    assert second.degrees == 90 and second.record["how"] == "vision and ink agree" and len(calls) == 2 * plan_orient_vote.VOTES


def test_the_answer_is_remembered_for_the_next_call():
    async def go():
        meta = await stored_plan(180)
        calls: list[str] = []
        await plan_orient.oriented_plan(meta["id"], "m", canned(180, calls))
        again = await plan_orient.oriented_plan(meta["id"], "m", canned(90, calls))
        return again, calls

    again, calls = run(go())
    assert again.degrees == 180 and len(calls) == plan_orient_vote.VOTES and again.record["votes"][0]["degrees"] == 180


def test_vision_and_ink_on_different_axes_the_ink_decides_the_axis_and_vision_the_flip():
    async def go():
        meta = await stored_plan(270)  # the text really runs vertically
        calls: list[str] = []
        return await plan_orient.oriented_plan(meta["id"], "m", canned(0, calls))  # vision says 0: the wrong axis

    got = run(go())
    assert got.degrees == 90 and got.record["how"] == "ink axis, vision flip"  # vision answered 0 (< 180): no flip added
    assert got.record["ink_axis"] == 90


def test_ink_scores_tell_the_axis_of_a_text_block_at_every_rotation():
    for turn in (0, 90, 180, 270):
        im = rgb(text_plan(turn))
        scores = text_orientation_scores(im)
        axis = local_axis(scores)
        assert axis == (turn % 180), (turn, scores)
        assert scores[0] == scores[180] and scores[90] == scores[270]


def test_ink_scores_do_not_decide_on_a_blank_page():
    assert local_axis(text_orientation_scores(Image.new("RGB", (300, 200), "white"))) is None


@pytest.mark.parametrize(("vision", "axis", "expected"), [
    (90, 90, (90, "vision and ink agree")), (180, 0, (180, "vision and ink agree")),
    (0, None, (0, "vision")), (270, None, (270, "vision")),
    (90, 0, (0, "ink axis, vision flip")), (180, 90, (270, "ink axis, vision flip")), (270, 0, (180, "ink axis, vision flip")),
    (None, 90, (90, "local ink axis only")), (None, None, (0, "no answer")),
])
def test_decide_combines_vision_and_ink(vision, axis, expected):
    assert decide(vision, axis) == expected


def test_the_grid_has_four_labelled_cells_and_majority_wins():
    grid = rgb(plan_orient_vote.grid_jpeg(text_plan(0)))
    assert grid.size[0] == grid.size[1] and grid.size[0] <= 2 * plan_orient_vote.THUMB_PX
    votes = [{"degrees": 90, "confidence": 0.4}, {"degrees": 180, "confidence": 0.9}, {"degrees": 90, "confidence": 0.5}]
    assert plan_orient_vote.majority(votes) == 90 and plan_orient_vote.majority([]) is None
    assert plan_orient_vote.majority(votes[:2]) == 180  # a tie goes to the higher confidence
