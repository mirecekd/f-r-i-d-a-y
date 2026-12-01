# backend/tests/test_browse_actions.py
"""Computer Use action mapping: normalised coordinates, every action, readable errors."""

import pytest
from browse_fakes import FakePage, sync

from app.browse.actions import HANDLERS, run_action, to_px


@pytest.mark.parametrize(
    ("value", "size", "px"), [(0, 1280, 0), (500, 1280, 640), (999, 1280, 1278), (1000, 800, 799), (-5, 800, 0), ("250", 800, 200)]
)
def test_to_px(value, size, px):
    assert to_px(value, size) == px


@sync
async def test_every_action_dispatches():
    page = FakePage()
    cases = {
        "open_web_browser": {},
        "wait_5_seconds": {},
        "go_back": {},
        "go_forward": {},
        "search": {},
        "navigate": {"url": "https://example.com/x"},
        "click_at": {"x": 500, "y": 500},
        "hover_at": {"x": 0, "y": 999},
        "type_text_at": {"x": 100, "y": 100, "text": "hi"},
        "key_combination": {"keys": "Control+C"},
        "scroll_document": {"direction": "down"},
        "scroll_at": {"x": 500, "y": 500, "direction": "up", "magnitude": 500},
        "drag_and_drop": {"x": 0, "y": 0, "destination_x": 999, "destination_y": 999},
    }
    assert set(cases) == set(HANDLERS)
    for name, args in cases.items():
        assert await run_action(page, name, args) is None, name
    calls = page.calls
    assert ("click", 640, 400) in calls and ("move", 0, 799) in calls
    assert ("scroll", 640, 400, 0, 600) in calls and ("scroll", 640, 400, 0, -400) in calls
    assert ("drag", 0, 0, 1278, 799) in calls and ("wait", 5) in calls and ("press", "Control+C") in calls


@sync
async def test_type_text_at_clears_types_and_enters():
    page = FakePage()
    await run_action(page, "type_text_at", {"x": 500, "y": 500, "text": "abc"})
    assert page.calls == [("click", 640, 400), ("press", "Control+A"), ("press", "Backspace"), ("type", "abc"), ("press", "Enter")]
    page = FakePage()
    await run_action(page, "type_text_at", {"x": 1, "y": 1, "text": "q", "press_enter": False, "clear_before_typing": False})
    assert page.calls[-1] == ("type", "q") and len(page.calls) == 2


@pytest.mark.parametrize(
    ("name", "args"),
    [("fly", {}), ("click_at", {"x": 5}), ("click_at", {"x": "a", "y": 1}), ("navigate", {}), ("scroll_document", {"direction": "in"}),
     ("key_combination", {})],
)
@sync
async def test_bad_action_returns_error_text(name, args):
    page = FakePage()
    err = await run_action(page, name, args)
    assert err and page.calls == []
