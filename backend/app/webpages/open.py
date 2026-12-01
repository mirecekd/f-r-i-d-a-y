# backend/app/webpages/open.py
"""Model tool `open_page`: ask the browser to open an allow-listed site in a big separate window.

Sites such as the world dashboard forbid framing (X-Frame-Options), so the user's own browser opens them with
window.open. The page is not fetched here: the allow-list (built-ins plus FRIDAY_OPEN_SITES) is the safety check.
"""

import os
from typing import Any
from urllib.parse import urlsplit

from app.tools_friday.ctx import Ctx
from app.voice.tools import Tool, ToolRegistry

BUILTIN_SITES = {"worldmonitor": "https://www.worldmonitor.app/dashboard"}
MAX_URL = 300
MAX_TITLE = 80
_ONLY_LISTED = "I can only open listed sites"


def open_sites() -> dict[str, str]:
    """Built-in sites plus `key=https://url` entries of FRIDAY_OPEN_SITES (invalid entries are ignored)."""
    sites = dict(BUILTIN_SITES)
    for entry in os.getenv("FRIDAY_OPEN_SITES", "").split(","):
        key, sep, url = entry.strip().partition("=")
        key = key.strip().lower()
        if sep and key and url_host(url.strip()) is not None:
            sites[key] = url.strip()
    return sites


def url_host(url: str) -> str | None:
    """Lower-case host of a plain https URL without credentials, else None."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL or any(c.isspace() or ord(c) < 32 for c in url):
        return None
    try:
        parts = urlsplit(url)
        host = parts.hostname
        parts.port  # noqa: B018  (raises ValueError on a bad port)
    except ValueError:
        return None
    if parts.scheme != "https" or not host or parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return None
    return host.lower()


def allowed_hosts() -> list[str]:
    return sorted({h for u in open_sites().values() if (h := url_host(u))})


def _refuse(why: str) -> dict[str, Any]:
    keys = ", ".join(sorted(open_sites()))
    return {"error": f"{why}. {_ONLY_LISTED} (https only): {keys}. Use the site argument with one of these keys."}


def resolve(args: dict[str, Any]) -> tuple[str, str] | dict[str, Any]:
    """(url, title) to open, or an {error} dict."""
    sites = open_sites()
    site = args.get("site")
    url = args.get("url")
    if isinstance(site, str) and site.strip():
        key = site.strip().lower()
        if key not in sites:
            return _refuse(f"unknown site {key[:40]!r}")
        url, default_title = sites[key], key
    elif isinstance(url, str) and url.strip():
        url = url.strip()
        default_title = url_host(url) or "page"
    else:
        return _refuse("give a site key or an https url")
    host = url_host(url)
    if host is None:
        return _refuse("the url must be a plain https address without credentials, at most 300 characters")
    if host not in allowed_hosts():
        return _refuse("that host is not allowed")
    title = args.get("title")
    title = " ".join(title.split())[:MAX_TITLE] if isinstance(title, str) and title.strip() else default_title
    return url, title


def register_open_tool(registry: ToolRegistry, ctx: Ctx) -> None:
    async def open_page(a: dict[str, Any]) -> dict[str, Any]:
        found = resolve(a)
        if isinstance(found, dict):
            return found
        url, title = found
        await ctx.emit({"t": "open_page", "url": url, "title": title, "hosts": allowed_hosts()})
        return {"ok": True, "opened": title,
                "note": "a browser window was requested; the browser may ask to allow pop-ups"}

    keys = ", ".join(sorted(BUILTIN_SITES))
    registry.register(Tool(
        "open_page", "Open a listed website in a large separate browser window (the site cannot be embedded in the scene). "
        "Call it when the user asks for the world monitor, the world dashboard or the news map (site=worldmonitor). "
        f"Built-in site keys: {keys}; the operator may list more. Only listed https sites are allowed.",
        {"type": "object", "properties": {
            "site": {"type": "string", "description": "short site key, e.g. worldmonitor"},
            "url": {"type": "string", "description": "https URL of a listed site (alternative to site)"},
            "title": {"type": "string", "description": "optional window label"}}}, open_page))
