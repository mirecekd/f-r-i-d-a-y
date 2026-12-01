# backend/tests/test_browse_agent.py
"""The browse turn loop with a fake page and a fake model: answer, limits, cancel, guard, needs_user stops."""

import asyncio

from browse_fakes import FakePage, Frames, ScriptedModel, call, reply, response_of, sync

from app.browse import agent
from app.browse.guard import NavigationGuard


async def public(host, port):
    return ["93.184.216.34"]


def guard():
    return NavigationGuard({"example.com"}, [], public)


async def go(model, page=None, max_turns=20, wall: float = 180, g=None):
    frames = Frames()
    page = page or FakePage()
    result = await agent.run(page, g or guard(), model, "find the heading", frames, max_turns, wall)
    return result, page, frames


@sync
async def test_answer_after_actions():
    model = ScriptedModel([reply(call("click_at", x=500, y=500)), reply("The heading is Example Domain")])
    result, page, frames = await go(model)
    assert result.ok and result.summary == "The heading is Example Domain" and result.turns == 2
    assert result.pages == ["https://example.com/"]
    assert page.calls == [("click", 640, 400)]
    assert [n for _, n in frames.items] == ["start", "click_at"]
    # the second request carries the function response with a screenshot
    last = response_of(model.seen[1])
    assert last.name == "click_at" and last.parts


@sync
async def test_max_turns():
    result, _, _ = await go(ScriptedModel([]), max_turns=3)
    assert not result.ok and result.turns == 3 and "3 turns" in result.summary


@sync
async def test_turn_cap_is_twenty():
    result, _, _ = await go(ScriptedModel([]), max_turns=500)
    assert result.turns == agent.MAX_TURNS


@sync
async def test_wall_clock():
    async def slow(contents):
        await asyncio.sleep(5)

    result, _, _ = await go(slow, wall=0.05)
    assert not result.ok and "time limit" in result.summary


@sync
async def test_cancel_propagates():
    started = asyncio.Event()

    async def hang(contents):
        started.set()
        await asyncio.sleep(60)

    task = asyncio.create_task(go(hang))
    await started.wait()
    task.cancel()
    try:
        await task
        raise AssertionError("not cancelled")
    except asyncio.CancelledError:
        pass


@sync
async def test_host_refused_is_told_to_the_model_and_page_untouched():
    model = ScriptedModel([reply(call("navigate", url="https://evil.test/")), reply("could not")])
    result, page, _ = await go(model)
    assert page.calls == []
    resp = response_of(model.seen[1]).response or {}
    assert "host not allowed" in resp["error"]
    assert result.ok


@sync
async def test_unknown_action_goes_back_as_error():
    model = ScriptedModel([reply(call("teleport")), reply("sorry")])
    await go(model)
    assert "unknown action" in (response_of(model.seen[1]).response or {})["error"]


@sync
async def test_safety_decision_stops_with_needs_user():
    model = ScriptedModel([reply(call("click_at", x=1, y=1, safety_decision={"decision": "require_confirmation", "explanation": "cookie banner"}))])
    result, page, _ = await go(model)
    assert result.needs_user and "cookie banner" in result.needs_user and page.calls == []


@sync
async def test_risky_text_stops_before_acting():
    model = ScriptedModel([reply("Now I will click Place order to pay", call("click_at", x=1, y=1))])
    result, page, _ = await go(model)
    assert result.needs_user and page.calls == []


@sync
async def test_login_page_stops_after_navigation():
    page = FakePage("https://example.com/login")
    model = ScriptedModel([reply(call("wait_5_seconds"))])
    result, _, _ = await go(model, page)
    assert result.needs_user and "login" in result.needs_user


@sync
async def test_model_error_text_and_empty_reply():
    result, _, _ = await go(ScriptedModel([None]))
    assert not result.ok and "nothing" in result.summary


@sync
async def test_action_exception_becomes_error_for_model():
    class Broken(FakePage):
        async def click(self, x, y):
            raise TimeoutError("slow")

    model = ScriptedModel([reply(call("click_at", x=1, y=1)), reply("giving up")])
    result, _, _ = await go(model, Broken())
    assert result.ok and "click_at failed" in (response_of(model.seen[1]).response or {})["error"]


@sync
async def test_old_screenshots_are_pruned():
    model = ScriptedModel([reply(call("wait_5_seconds")) for _ in range(6)] + [reply("done")])
    await go(model)
    last = model.seen[-1]
    with_shots = [p for c in last for p in c.parts or [] if p.function_response and p.function_response.parts]
    assert len(with_shots) == agent.KEEP_SCREENSHOTS
