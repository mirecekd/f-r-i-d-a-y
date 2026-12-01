# backend/app/browse/actions.py
"""Computer Use function calls -> page operations. Coordinates arrive normalised 0..999 and are mapped to the 1280x800 viewport."""

from typing import Any, Protocol

VIEW_W = 1280
VIEW_H = 800
GRID = 1000
SCROLL_DOC_PX = 600
SCROLL_AT_DEFAULT = 800


class BrowserPage(Protocol):
    """What the agent needs from a page; runner.py adapts Playwright to it, tests use a fake."""

    @property
    def url(self) -> str: ...
    async def goto(self, url: str) -> None: ...
    async def back(self) -> None: ...
    async def forward(self) -> None: ...
    async def click(self, x: int, y: int) -> None: ...
    async def move(self, x: int, y: int) -> None: ...
    async def type_text(self, text: str) -> None: ...
    async def press(self, keys: str) -> None: ...
    async def scroll(self, x: int, y: int, dx: int, dy: int) -> None: ...
    async def drag(self, x1: int, y1: int, x2: int, y2: int) -> None: ...
    async def wait(self, seconds: float) -> None: ...
    async def screenshot(self) -> bytes: ...


class ActionError(ValueError):
    """The model asked for something we cannot do; the message goes back to the model."""


def to_px(value: Any, size: int) -> int:
    try:
        n = float(value)
    except (TypeError, ValueError) as e:
        raise ActionError(f"coordinate {value!r} is not a number") from e
    return min(size - 1, max(0, int(n / GRID * size)))


def _xy(args: dict[str, Any], kx: str = "x", ky: str = "y") -> tuple[int, int]:
    if kx not in args or ky not in args:
        raise ActionError(f"missing {kx} / {ky}")
    return to_px(args[kx], VIEW_W), to_px(args[ky], VIEW_H)


def _scroll_delta(direction: Any, amount: int) -> tuple[int, int]:
    deltas = {"up": (0, -amount), "down": (0, amount), "left": (-amount, 0), "right": (amount, 0)}
    if direction not in deltas:
        raise ActionError("direction must be up, down, left or right")
    return deltas[direction]


async def _type_text_at(page: BrowserPage, a: dict[str, Any]) -> None:
    x, y = _xy(a)
    await page.click(x, y)
    if a.get("clear_before_typing", True):
        await page.press("Control+A")
        await page.press("Backspace")
    await page.type_text(str(a.get("text", "")))
    if a.get("press_enter", True):
        await page.press("Enter")


async def _scroll_at(page: BrowserPage, a: dict[str, Any]) -> None:
    x, y = _xy(a)
    magnitude = to_px(a.get("magnitude", SCROLL_AT_DEFAULT), VIEW_H) if "magnitude" in a else SCROLL_AT_DEFAULT
    dx, dy = _scroll_delta(a.get("direction"), magnitude)
    await page.scroll(x, y, dx, dy)


async def _drag(page: BrowserPage, a: dict[str, Any]) -> None:
    x1, y1 = _xy(a)
    x2, y2 = _xy(a, "destination_x", "destination_y")
    await page.drag(x1, y1, x2, y2)


async def _click(page: BrowserPage, a: dict[str, Any]) -> None:
    await page.click(*_xy(a))


async def _hover(page: BrowserPage, a: dict[str, Any]) -> None:
    await page.move(*_xy(a))


async def _key(page: BrowserPage, a: dict[str, Any]) -> None:
    keys = a.get("keys")
    if not isinstance(keys, str) or not keys:
        raise ActionError("keys is missing")
    await page.press(keys)


async def _navigate(page: BrowserPage, a: dict[str, Any]) -> None:
    url = a.get("url")
    if not isinstance(url, str) or not url:
        raise ActionError("url is missing")
    await page.goto(url)


async def _scroll_document(page: BrowserPage, a: dict[str, Any]) -> None:
    dx, dy = _scroll_delta(a.get("direction"), SCROLL_DOC_PX)
    await page.scroll(VIEW_W // 2, VIEW_H // 2, dx, dy)


async def _noop(page: BrowserPage, a: dict[str, Any]) -> None:
    return None


async def _wait(page: BrowserPage, a: dict[str, Any]) -> None:
    await page.wait(5)


async def _back(page: BrowserPage, a: dict[str, Any]) -> None:
    await page.back()


async def _forward(page: BrowserPage, a: dict[str, Any]) -> None:
    await page.forward()


async def _search(page: BrowserPage, a: dict[str, Any]) -> None:
    await page.goto("https://www.google.com/")


HANDLERS = {
    "open_web_browser": _noop,
    "wait_5_seconds": _wait,
    "go_back": _back,
    "go_forward": _forward,
    "search": _search,
    "navigate": _navigate,
    "click_at": _click,
    "hover_at": _hover,
    "type_text_at": _type_text_at,
    "key_combination": _key,
    "scroll_document": _scroll_document,
    "scroll_at": _scroll_at,
    "drag_and_drop": _drag,
}


async def run_action(page: BrowserPage, name: str, args: dict[str, Any]) -> str | None:
    """Performs one action; returns an error text for the model, or None when it worked."""
    handler = HANDLERS.get(name)
    if handler is None:
        return f"unknown action {name!r}; use one of: {', '.join(HANDLERS)}"
    try:
        await handler(page, args)
    except ActionError as e:
        return str(e)
    return None
