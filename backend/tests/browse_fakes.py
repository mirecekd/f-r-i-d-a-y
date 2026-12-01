# backend/tests/browse_fakes.py
"""Fake page and fake Computer Use model for the browse tests (no browser, no network)."""

import asyncio
import functools
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from google.genai import types


def sync(fn: Callable[..., Awaitable[None]]) -> Callable[..., None]:
    """Run an async test with asyncio.run (the suite has no async pytest plugin)."""

    @functools.wraps(fn)
    def wrapper(*a: Any, **k: Any) -> None:
        asyncio.run(fn(*a, **k))

    return wrapper


class FakePage:
    def __init__(self, url: str = "https://example.com/") -> None:
        self._url = url
        self.calls: list[tuple[Any, ...]] = []
        self.shots = 0

    @property
    def url(self) -> str:
        return self._url

    async def goto(self, url: str) -> None:
        self.calls.append(("goto", url))
        self._url = url

    async def back(self) -> None:
        self.calls.append(("back",))

    async def forward(self) -> None:
        self.calls.append(("forward",))

    async def click(self, x: int, y: int) -> None:
        self.calls.append(("click", x, y))

    async def move(self, x: int, y: int) -> None:
        self.calls.append(("move", x, y))

    async def type_text(self, text: str) -> None:
        self.calls.append(("type", text))

    async def press(self, keys: str) -> None:
        self.calls.append(("press", keys))

    async def scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        self.calls.append(("scroll", x, y, dx, dy))

    async def drag(self, x1: int, y1: int, x2: int, y2: int) -> None:
        self.calls.append(("drag", x1, y1, x2, y2))

    async def wait(self, seconds: float) -> None:
        self.calls.append(("wait", seconds))

    async def screenshot(self) -> bytes:
        self.shots += 1
        return b"\xff\xd8jpeg" + bytes([self.shots])


def call(name: str, **args: Any) -> types.Part:
    return types.Part(function_call=types.FunctionCall(name=name, args=args))


def response_of(contents: list[types.Content]) -> types.FunctionResponse:
    """The FunctionResponse in the last user message of a request the fake model received."""
    part = (contents[-1].parts or [])[0]
    assert part.function_response is not None
    return part.function_response


def reply(*parts: types.Part | str) -> types.Content:
    return types.Content(role="model", parts=[types.Part(text=p) if isinstance(p, str) else p for p in parts])


class ScriptedModel:
    """`decide` that returns the scripted replies in order and records the contents it was given."""

    def __init__(self, replies: Sequence[types.Content | None]) -> None:
        self.replies = list(replies)
        self.seen: list[list[types.Content]] = []

    async def __call__(self, contents: list[types.Content]) -> types.Content | None:
        self.seen.append(list(contents))
        return self.replies.pop(0) if self.replies else reply(call("wait_5_seconds"))


class Frames:
    def __init__(self) -> None:
        self.items: list[tuple[bytes, str]] = []

    async def __call__(self, jpeg: bytes, note: str) -> None:
        self.items.append((jpeg, note))
