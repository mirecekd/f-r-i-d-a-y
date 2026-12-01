# backend/tests/test_web_sets.py
"""web_model_set: query variants, title matching, collection preference, side, same_frame guess and rate-limited terms (no network)."""

import asyncio
from typing import Any

import pytest
from web_catalog_helpers import api, net_of, page
from web_helpers import http_answer

from app.assets.tools import register_asset_tools
from app.assets.web import commons, ratelimit, sets, sets_logic
from app.scene import SceneStore
from app.tools_friday.ctx import Ctx
from app.voice.tools import ToolRegistry


def hit(title: str, author: str = "A. Author"):
    h = commons.hit_of(page(title, artist=author))
    assert h is not None
    return h


def test_variants_are_term_bone_and_bodyparts3d_deduplicated():
    assert sets_logic.variants("Radius") == ["Radius", "Radius bone", "BodyParts3D Radius"]
    assert sets_logic.variants("bone bone")[0] == "bone bone"
    assert len(sets_logic.variants("humerus")) == 3


@pytest.mark.parametrize("term,title,found", [
    ("radius", "Radius bone.stl", True), ("ulna", "Ulna (bone).stl", True), ("humerus", "BodyParts3D Humerus.stl", True),
    ("carpal", "BodyParts3D Calpal bones (left hand).stl", True), ("radius", "BodyParts3D Ulna.stl", False),
    ("rib", "BodyParts3D Third rib.stl", True), ("scapula", "Scapulae of a cat.stl", False)])
def test_title_matching(term, title, found):
    assert (sets_logic.match_score(term, hit(title)) > 0) is found


def test_tight_titles_score_higher():
    assert sets_logic.match_score("radius", hit("Radius.stl")) > sets_logic.match_score("radius", hit("Radius and ulna of a cat skeleton.stl"))


def test_side_of_title():
    assert [sets_logic.side_of(t) for t in ("Left Humerus", "Right humerus", "BodyParts3D Humerus", "Left and right hand")] == [
        "left", "right", "none", "none"]


def pools() -> dict[str, list]:
    return {
        "humerus": [hit("Human humerus 1.stl", "Nevit"), hit("BodyParts3D Humerus.stl"), hit("Left Humerus.stl", "Z")],
        "radius": [hit("Radius bone.stl", "Someone"), hit("BodyParts3D Radius.stl")],
        "scapula": [hit("BodyParts3D Scapula.stl")]}


def test_choose_prefers_the_collection_that_covers_most_terms_and_is_same_frame():
    picks, same = sets_logic.choose(["humerus", "radius", "scapula"], pools())
    assert [p.hit.title for p in picks if p.hit] == ["BodyParts3D Humerus", "BodyParts3D Radius", "BodyParts3D Scapula"]
    assert same is True


def test_choose_honours_the_collection_marker():
    picks, same = sets_logic.choose(["humerus", "radius"], pools(), collection="Nevit")
    assert picks[0].hit and picks[0].hit.author == "Nevit"
    assert same is False  # radius only exists elsewhere


def test_choose_prefers_right_or_unsided_over_left_and_reports_the_side():
    picks, _ = sets_logic.choose(["humerus"], {"humerus": [hit("Left Humerus.stl"), hit("Right Humerus.stl")]})
    assert picks[0].hit and picks[0].side == "right"
    only_left, _ = sets_logic.choose(["humerus"], {"humerus": [hit("Left Humerus.stl")]})
    assert only_left[0].side == "left"
    assert sets_logic.overall_side(["right", "none"]) == "right" and sets_logic.overall_side(["left", "right"]) == "mixed"


def test_same_upload_group_is_same_frame_and_different_authors_are_not():
    a, same = sets_logic.choose(["humerus", "ulna"], {"humerus": [hit("Arm humerus.stl", "X")], "ulna": [hit("Arm ulna.stl", "X")]})
    assert same
    _, same = sets_logic.choose(["humerus", "ulna"], {"humerus": [hit("Arm humerus.stl", "X")], "ulna": [hit("Other ulna.stl", "Y")]})
    assert not same


def test_find_set_uses_variants_categories_and_reports_missing(monkeypatch):
    queries: list[str] = []

    async def fake_search(source, net, query, limit):
        queries.append(query)
        known = {"bodyparts3d humerus": [hit("BodyParts3D Humerus.stl")], "radius bone": [hit("Radius bone.stl")]}
        return known.get(query.lower(), [])

    async def fake_category(source, net, name, limit=500):
        return [hit("BodyParts3D Scapula.stl")] if name == sets_logic.CATEGORIES[0] else []

    monkeypatch.setattr(commons, "search", fake_search)
    monkeypatch.setattr(commons, "category_files", fake_category)
    out = asyncio.run(sets.find_set(["humerus", "radius", "scapula", "femur2"]))
    assert {"humerus", "humerus bone", "bodyparts3d humerus", "radius bone"} <= {q.lower() for q in queries}
    titles = {p["term"]: p.get("title") for p in out["parts"]}
    assert titles["humerus"] == "BodyParts3D Humerus" and titles["scapula"] == "BodyParts3D Scapula"
    assert out["missing"] == ["femur2"] and out["same_frame"] is False and out["ok"]


def test_find_set_rate_limited_is_a_note_not_an_exception():
    net, _ = net_of(*[http_answer(429, "text/plain", b"slow")] * 12)
    out = asyncio.run(sets.find_set(["humerus"], net=net))
    assert out["ok"] and out["parts"][0]["found"] is False
    assert any("rate limiting" in v for v in out["skipped_sources"].values())


def test_find_set_with_real_fake_commons_answers():
    net, _ = net_of(api(), api(), api(page("BodyParts3D Humerus.stl")), api(), api())
    out = asyncio.run(sets.find_set(["humerus"], net=net))
    assert out["parts"][0]["title"] == "BodyParts3D Humerus" and out["same_frame"] is True and out["handles"] == [
        "commons:File:BodyParts3D Humerus.stl"]


def test_tool_is_registered_and_validates_input():
    registry = ToolRegistry()

    async def noop(_m: dict[str, Any]) -> None:
        return None

    register_asset_tools(registry, Ctx(SceneStore(), noop))
    tool = registry.tools["web_model_set"]
    assert tool.long and "bone by bone" in tool.description
    assert "error" in asyncio.run(tool.handler({"query_terms": []})) and "error" in asyncio.run(tool.handler({"query_terms": [1]}))
    assert ratelimit.cache_get("nothing") is None


def test_prompts_point_assemblies_to_the_set_tools():
    from app.agent.prompt import AGENT_PROMPT, CHAT_PROMPT
    from app.voice.prompt import SYSTEM_PROMPT

    for prompt in (AGENT_PROMPT, CHAT_PROMPT, SYSTEM_PROMPT):
        assert "web_model_set" in prompt and "web_model_place_set" in prompt
