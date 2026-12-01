# backend/tests/test_web_ratelimit.py
"""Polite web catalog access: token bucket with a fake clock, Retry-After, 429 and 5xx retries, skip notes, user agent, search cache."""

import asyncio

import pytest
from web_catalog_helpers import api, net_of, page
from web_helpers import http_answer

from app.assets.web import commons, ratelimit
from app.assets.web import search as web_search
from app.assets.web.http import MAX_RETRIES, RateLimited, get, user_agent
from app.assets.web.sources import load_sources
from app.webpages.urlguard import UrlRefused

URL = "https://commons.wikimedia.org/w/api.php?x=1"
HOSTS = frozenset({"commons.wikimedia.org", "upload.wikimedia.org"})


class Clock:
    def __init__(self) -> None:
        self.t, self.sleeps = 0.0, []

    def __call__(self) -> float:
        return self.t

    async def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.t += s


def fetch(net):
    return asyncio.run(get(URL, HOSTS, net, max_bytes=10_000, total_s=5.0))


def test_bucket_allows_a_burst_of_three_then_one_per_1_2_seconds():
    clock = Clock()
    bucket = ratelimit.TokenBucket(1 / 1.2, 3, clock, clock.sleep)

    async def five():
        return [await bucket.acquire() for _ in range(5)]

    waits = asyncio.run(five())
    assert waits[:3] == [0.0, 0.0, 0.0]
    assert waits[3] == pytest.approx(1.2) and waits[4] == pytest.approx(1.2)


def test_bucket_refills_with_time():
    clock = Clock()
    bucket = ratelimit.TokenBucket(1.0, 2, clock, clock.sleep)

    async def run():
        await bucket.acquire()
        await bucket.acquire()
        clock.t += 10
        return await bucket.acquire()

    assert asyncio.run(run()) == 0.0


def test_rate_from_env_with_a_safe_fallback(monkeypatch):
    monkeypatch.setenv("FRIDAY_WEB_MODEL_RPS", "2")
    assert ratelimit.configured_rps() == 2.0
    for bad in ("0", "-1", "x", "999"):
        monkeypatch.setenv("FRIDAY_WEB_MODEL_RPS", bad)
        assert ratelimit.configured_rps() == ratelimit.DEFAULT_RPS


def test_user_agent_names_the_project_version_and_contact(monkeypatch):
    monkeypatch.setenv("FRIDAY_CONTACT", "ops@example.org")
    monkeypatch.delenv("FRIDAY_VERSION", raising=False)
    ua = user_agent().decode()
    assert ua.startswith("FridayAssets/") and "ops@example.org" in ua and "open-source" in ua
    monkeypatch.delenv("FRIDAY_CONTACT")
    assert "contact not configured" in user_agent().decode()


def test_user_agent_is_sent_on_the_wire(monkeypatch):
    monkeypatch.setenv("FRIDAY_CONTACT", "ops@example.org")
    net, fake = net_of(http_answer(200, "application/json", b"{}"))
    fetch(net)
    assert b"ops@example.org" in b"".join(fake.sent)


def test_429_is_retried_with_retry_after_then_succeeds(monkeypatch):
    waits = []

    async def pause(s):
        waits.append(s)

    monkeypatch.setattr(ratelimit, "pause", pause)
    net, fake = net_of(http_answer(429, "text/plain", b"slow", extra={"Retry-After": "3"}), http_answer(200, "application/json", b"{}"))
    assert fetch(net) == b"{}"
    assert 3.0 in waits and len(fake.connects) == 2


def test_retry_after_above_20_seconds_is_a_clear_error_without_retry():
    net, fake = net_of(http_answer(429, "text/plain", b"slow", extra={"Retry-After": "120"}))
    with pytest.raises(RateLimited, match="wait 120 s"):
        fetch(net)
    assert len(fake.connects) == 1


def test_429_gives_up_after_two_retries():
    net, fake = net_of(*[http_answer(429, "text/plain", b"slow")] * 5)
    with pytest.raises(RateLimited, match="rate limiting"):
        fetch(net)
    assert len(fake.connects) == MAX_RETRIES + 1


def test_5xx_is_retried_and_a_404_is_not():
    net, fake = net_of(http_answer(503, "text/plain", b"x"), http_answer(200, "application/json", b"{}"))
    assert fetch(net) == b"{}" and len(fake.connects) == 2
    net, fake = net_of(http_answer(404, "text/plain", b"x"), http_answer(200, "application/json", b"{}"))
    with pytest.raises(UrlRefused, match="404"):
        fetch(net)
    assert len(fake.connects) == 1


def test_rate_limited_source_is_a_skip_note_not_an_exception():
    net, _ = net_of(*[http_answer(429, "text/plain", b"slow")] * 3)
    res = asyncio.run(web_search.search_web("humerus", net=net))
    pub = web_search.public(res)
    assert res.hits == [] and pub["skipped_sources"] == ["commons"]
    assert "rate limiting" in pub["skipped_reasons"]["commons"]


def test_same_search_is_answered_from_the_cache():
    net, fake = net_of(api(page("BodyParts3D Humerus.stl")))
    source = load_sources()["commons"]
    first = asyncio.run(commons.search(source, net, "humerus", 3))
    second = asyncio.run(commons.search(source, net, "humerus", 3))
    assert [h.id for h in first] == [h.id for h in second] and len(fake.connects) == 1


def test_cache_expires_after_ten_minutes(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(ratelimit, "now", lambda: now[0])
    ratelimit.cache_put("k", [1])
    assert ratelimit.cache_get("k") == [1]
    now[0] += ratelimit.CACHE_TTL_S + 1
    assert ratelimit.cache_get("k") is None


def test_failed_search_is_not_cached():
    net, _ = net_of(*[http_answer(429, "text/plain", b"x")] * 3)
    source = load_sources()["commons"]
    with pytest.raises(RateLimited):
        asyncio.run(commons.search(source, net, "ulna", 3))
    assert ratelimit.cache_get("search|ulna|3") is None
