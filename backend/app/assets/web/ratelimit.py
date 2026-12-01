# backend/app/assets/web/ratelimit.py
"""Polite request pacing for the web catalogs: a token bucket per host and a 10-minute cache of search answers."""

import asyncio
import os
import time
from collections.abc import Awaitable, Callable
from typing import Any

DEFAULT_RPS = 1 / 1.2  # one request per 1.2 s
BURST = 3
CACHE_TTL_S = 600.0
CACHE_MAX = 200


def now() -> float:
    return time.monotonic()


async def pause(seconds: float) -> None:
    await asyncio.sleep(seconds)


def configured_rps() -> float:
    """Requests per second from FRIDAY_WEB_MODEL_RPS; anything unusable falls back to the polite default."""
    try:
        rps = float(os.getenv("FRIDAY_WEB_MODEL_RPS", ""))
    except ValueError:
        return DEFAULT_RPS
    return rps if 0 < rps <= 50 else DEFAULT_RPS


class TokenBucket:
    """`acquire` reserves a token at once and sleeps until it is due, so concurrent callers queue in order."""

    def __init__(self, rate: float, burst: int = BURST, clock: Callable[[], float] | None = None,
                 sleep: Callable[[float], Awaitable[None]] | None = None) -> None:
        self.rate, self.burst = rate, float(burst)
        self._clock, self._sleep = clock or now, sleep or pause
        self.tokens = self.burst
        self._stamp = self._clock()

    async def acquire(self) -> float:
        """Wait for a free slot; returns the seconds waited."""
        t = self._clock()
        self.tokens = min(self.burst, self.tokens + (t - self._stamp) * self.rate)
        self._stamp = t
        self.tokens -= 1
        wait = -self.tokens / self.rate if self.tokens < 0 else 0.0
        if wait > 0:
            await self._sleep(wait)
        return wait


LIMITERS: dict[str, TokenBucket] = {}


def limiter_for(host: str) -> TokenBucket:
    if host not in LIMITERS:
        LIMITERS[host] = TokenBucket(configured_rps())
    return LIMITERS[host]


_cache: dict[str, tuple[float, Any]] = {}


def cache_get(key: str) -> Any | None:
    entry = _cache.get(key)
    if entry is None or now() - entry[0] > CACHE_TTL_S:
        _cache.pop(key, None)
        return None
    return entry[1]


def cache_put(key: str, value: Any) -> None:
    if len(_cache) >= CACHE_MAX:
        _cache.pop(next(iter(_cache)))
    _cache[key] = (now(), value)


def reset() -> None:
    """Forget all buckets and cached answers (tests)."""
    LIMITERS.clear()
    _cache.clear()
