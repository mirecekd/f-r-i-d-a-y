# backend/app/browse/launch.py
"""How the browse browser is started: installed Google Chrome on a desktop host, the bundled Chromium in the `:browse` image."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

CHROME_BINARY = Path("/usr/bin/google-chrome")
CONTAINER_MARKERS = (Path("/.dockerenv"), Path("/run/.containerenv"))


def in_container() -> bool:
    return any(p.exists() for p in CONTAINER_MARKERS)


def launch_options(env: Mapping[str, str] | None = None, *, chrome_installed: bool | None = None,
                   is_root: bool | None = None, container: bool | None = None) -> dict[str, Any]:
    """Keyword arguments for `chromium.launch`.

    The `chrome` channel is used only when Google Chrome is installed and PLAYWRIGHT_BROWSERS_PATH is not set (that variable
    means the image carries its own Chromium). `--no-sandbox` is added only as root or inside a container: the Chromium sandbox
    needs user namespaces, which the default container runtime profile does not grant; the container itself is the isolation
    there, and every request still passes the NavigationGuard. On a desktop host the sandbox stays on.
    """
    e = os.environ if env is None else env
    chrome = CHROME_BINARY.exists() if chrome_installed is None else chrome_installed
    root = os.geteuid() == 0 if is_root is None else is_root
    boxed = in_container() if container is None else container
    args = ["--disable-dev-shm-usage"]
    if root or boxed:
        args.append("--no-sandbox")
    options: dict[str, Any] = {"headless": True, "args": args}
    if chrome and not e.get("PLAYWRIGHT_BROWSERS_PATH"):
        options["channel"] = "chrome"
    return options
