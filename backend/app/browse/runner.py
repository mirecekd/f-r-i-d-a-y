# backend/app/browse/runner.py
"""Playwright adapter: one fresh, isolated, headless Chrome or Chromium context per run, with every request checked by the NavigationGuard.

playwright is imported lazily (it is an optional dependency, see requirements-browse.txt).
"""

import contextlib
import logging
from collections.abc import AsyncIterator
from typing import Any

from app.browse.actions import VIEW_H, VIEW_W
from app.browse.guard import NavigationGuard
from app.browse.launch import launch_options

log = logging.getLogger("friday.browse")

INSTALL_HINT = "browse_task needs Playwright: pip install -r backend/requirements-browse.txt (Google Chrome must be installed, or use the :browse image)"
NAV_TIMEOUT_MS = 15_000
JPEG_QUALITY = 60
KEYS = {k.lower(): k for k in ("Control", "Shift", "Alt", "Meta", "Enter", "Escape", "Tab", "Backspace", "Delete", "Space",
                               "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "PageUp", "PageDown", "Home", "End")}
KEYS.update({"ctrl": "Control", "esc": "Escape", "return": "Enter", "cmd": "Meta", "command": "Meta"})


class BrowserUnavailable(RuntimeError):
    """Playwright or Chrome cannot be started; the message is safe to show."""


def normalise_keys(combo: str) -> str:
    """`ctrl+a` -> `Control+a`: Playwright key names are case sensitive."""
    return "+".join(KEYS.get(k.lower(), k) for k in combo.split("+"))


class PlaywrightPage:
    def __init__(self, page: Any) -> None:
        self._page = page

    @property
    def url(self) -> str:
        return self._page.url

    async def goto(self, url: str) -> None:
        await self._page.goto(url, wait_until="load", timeout=NAV_TIMEOUT_MS)

    async def back(self) -> None:
        await self._page.go_back(timeout=NAV_TIMEOUT_MS)

    async def forward(self) -> None:
        await self._page.go_forward(timeout=NAV_TIMEOUT_MS)

    async def click(self, x: int, y: int) -> None:
        await self._page.mouse.click(x, y)
        await self._settle()

    async def move(self, x: int, y: int) -> None:
        await self._page.mouse.move(x, y)

    async def type_text(self, text: str) -> None:
        await self._page.keyboard.type(text)

    async def press(self, keys: str) -> None:
        await self._page.keyboard.press(normalise_keys(keys))
        await self._settle()

    async def scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        await self._page.mouse.move(x, y)
        await self._page.mouse.wheel(dx, dy)

    async def drag(self, x1: int, y1: int, x2: int, y2: int) -> None:
        await self._page.mouse.move(x1, y1)
        await self._page.mouse.down()
        await self._page.mouse.move(x2, y2, steps=8)
        await self._page.mouse.up()

    async def wait(self, seconds: float) -> None:
        await self._page.wait_for_timeout(int(seconds * 1000))

    async def screenshot(self) -> bytes:
        return await self._page.screenshot(type="jpeg", quality=JPEG_QUALITY)

    async def _settle(self) -> None:
        with contextlib.suppress(Exception):  # a page that never goes idle is fine, the model sees the screenshot
            await self._page.wait_for_load_state("load", timeout=3000)


@contextlib.asynccontextmanager
async def open_page(guard: NavigationGuard) -> AsyncIterator[PlaywrightPage]:
    try:
        from playwright.async_api import async_playwright  # pyright: ignore[reportMissingImports]  (optional dependency)
    except ImportError as e:
        raise BrowserUnavailable(INSTALL_HINT) from e
    async with async_playwright() as pw:
        try:
            browser = await pw.chromium.launch(**launch_options())
        except Exception as e:
            raise BrowserUnavailable(f"The browser could not be started ({type(e).__name__}); install Google Chrome or use the :browse image") from e
        try:
            context = await browser.new_context(
                viewport={"width": VIEW_W, "height": VIEW_H}, accept_downloads=False, service_workers="block",
                permissions=[], java_script_enabled=True,
            )

            async def route(r: Any) -> None:
                why = await guard.refusal(r.request.url)
                if why:
                    log.info("browse: refused %s", why)
                    await r.abort("blockedbyclient")
                else:
                    await r.continue_()

            await context.route("**/*", route)
            if hasattr(context, "route_web_socket"):
                await context.route_web_socket("**/*", lambda ws: ws.close())
            page = await context.new_page()
            context.on("page", lambda p: p.close() if p is not page else None)  # popups and new tabs are closed
            page.on("download", lambda d: d.cancel())
            yield PlaywrightPage(page)
        finally:
            await browser.close()
