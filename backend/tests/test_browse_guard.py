# backend/tests/test_browse_guard.py
"""Navigation allow-list: env hosts, run hosts, private addresses, schemes."""

import pytest
from browse_fakes import sync

from app.browse.guard import NavigationGuard, env_patterns, host_matches, start_host
from app.webpages.urlguard import UrlRefused


async def public(host, port):
    return ["93.184.216.34"]


async def private(host, port):
    return ["10.0.0.5"]


@pytest.mark.parametrize(
    ("host", "pattern", "ok"),
    [("a.example.com", "*.example.com", True), ("example.com", "*.example.com", False), ("example.com", "example.com", True),
     ("a.example.com", "example.com", False), ("evilexample.com", "*.example.com", False)],
)
def test_host_matches(host, pattern, ok):
    assert host_matches(host, pattern) is ok


def test_env_patterns(monkeypatch):
    monkeypatch.setenv("FRIDAY_BROWSE_HOSTS", " Example.com , *.Shop.test,,")
    assert env_patterns() == ["example.com", "*.shop.test"]


@sync
async def test_run_host_and_env_host_allowed():
    g = NavigationGuard({"example.com"}, ["*.shop.test"], public)
    assert await g.refusal("https://example.com/a?utm_source=x") is None
    assert await g.refusal("https://www.shop.test/") is None


@pytest.mark.parametrize(
    "url",
    ["https://other.org/", "file:///etc/passwd", "chrome://settings", "about:blank", "ftp://example.com/", "http://127.0.0.1/",
     "http://example.com:22/", "https://user:pw@example.com/", "http://[::1]/", "http://localhost/"],
)
@sync
async def test_refused(url):
    g = NavigationGuard({"example.com", "127.0.0.1", "localhost"}, [], public)
    assert await g.refusal(url)
    assert g.refused


@sync
async def test_host_not_allowed_message():
    g = NavigationGuard({"example.com"}, [], public)
    assert "host not allowed" in (await g.refusal("https://other.org/") or "")


@sync
async def test_allowed_name_resolving_to_private_address_is_refused():
    g = NavigationGuard({"example.com"}, [], private)
    assert "forbidden address" in (await g.refusal("https://example.com/") or "")


def test_start_host():
    assert start_host("HTTPS://Example.COM/x") == "example.com"
    with pytest.raises(UrlRefused):
        start_host("http://localhost/")
