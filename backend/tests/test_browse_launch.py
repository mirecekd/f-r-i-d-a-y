# backend/tests/test_browse_launch.py
import asyncio
import sys
import types
from typing import Any

import pytest

from app.browse import runner
from app.browse.guard import NavigationGuard
from app.browse.launch import launch_options


def opts(env: dict[str, str] | None = None, chrome: bool = False, root: bool = False, box: bool = False) -> dict[str, Any]:
    return launch_options(env or {}, chrome_installed=chrome, is_root=root, container=box)


def test_desktop_with_chrome_uses_the_chrome_channel_and_keeps_the_sandbox() -> None:
    o = opts(chrome=True)
    assert o["channel"] == "chrome" and o["headless"] is True
    assert o["args"] == ["--disable-dev-shm-usage"]


def test_no_chrome_falls_back_to_bundled_chromium() -> None:
    assert "channel" not in opts(chrome=False)


def test_browsers_path_forces_bundled_chromium_even_when_chrome_exists() -> None:
    assert "channel" not in opts({"PLAYWRIGHT_BROWSERS_PATH": "/ms-playwright"}, chrome=True)
    assert opts({"PLAYWRIGHT_BROWSERS_PATH": ""}, chrome=True)["channel"] == "chrome"


@pytest.mark.parametrize(("root", "box", "sandbox_off"), [(False, False, False), (True, False, True), (False, True, True), (True, True, True)])
def test_no_sandbox_only_as_root_or_in_a_container(root: bool, box: bool, sandbox_off: bool) -> None:
    assert ("--no-sandbox" in opts(root=root, box=box)["args"]) is sandbox_off


def test_open_page_launches_with_the_chosen_options(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    class FakeBrowser:
        async def new_context(self, **_: Any) -> Any:
            raise RuntimeError("stop after launch")

        async def close(self) -> None:
            seen["closed"] = True

    class FakeChromium:
        async def launch(self, **kw: Any) -> FakeBrowser:
            seen.update(kw)
            return FakeBrowser()

    class FakePw:
        chromium = FakeChromium()

        async def __aenter__(self) -> "FakePw":
            return self

        async def __aexit__(self, *_: Any) -> None:
            return None

    api = types.ModuleType("playwright.async_api")
    api.async_playwright = FakePw  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setitem(sys.modules, "playwright.async_api", api)
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", "/ms-playwright")
    monkeypatch.setattr(runner, "launch_options", lambda: launch_options(chrome_installed=True, is_root=False, container=True))

    async def go() -> None:
        async with runner.open_page(NavigationGuard(set())):
            pass

    with pytest.raises(RuntimeError, match="stop after launch"):
        asyncio.run(go())
    assert "channel" not in seen and "--no-sandbox" in seen["args"] and seen["closed"] is True
