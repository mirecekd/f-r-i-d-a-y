# backend/app/assets/web/http.py
"""Guarded GET for the web catalogs: https only, port 443, only the hosts of the source (also after every redirect), public IPs
only with the connection pinned to the checked address, no compression, capped body. Reuses the page fetcher's guard."""

import asyncio
import os
from dataclasses import dataclass, field
from urllib.parse import urljoin

import httpcore

from app import __version__
from app.assets.web import ratelimit
from app.webpages import fetch as page_fetch
from app.webpages.pinned import tls_context
from app.webpages.urlguard import Resolver, UrlRefused, parse_target, public_ips, system_resolver

MAX_REDIRECTS = 3
MAX_RETRIES = 2
MAX_RETRY_AFTER_S = 20.0
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class RateLimited(UrlRefused):
    """The catalog asked us to slow down (HTTP 429) or to wait longer than we are willing to."""


def user_agent() -> bytes:
    """Wikimedia asks for a descriptive agent with contact data: project, version and FRIDAY_CONTACT (no default personal data)."""
    contact = "".join(c for c in os.getenv("FRIDAY_CONTACT", "") if c.isprintable()).strip()[:100] or "contact not configured"
    version = os.getenv("FRIDAY_VERSION") or __version__
    return f"FridayAssets/{version} (open-source 3D assistant; model import; {contact})".encode("ascii", "replace")


def retry_after_s(head: dict[str, str]) -> float | None:
    value = head.get("retry-after", "").strip()
    return float(value) if value.isdigit() else None


def max_model_bytes() -> int:
    try:
        return int(float(os.getenv("FRIDAY_MODEL_MAX_MB", "60")) * 1024 * 1024)
    except ValueError:
        return 60 * 1024 * 1024


@dataclass
class Net:
    """The network seam: a resolver and a socket backend factory; tests replace both."""
    resolver: Resolver = field(default=system_resolver)
    backend: page_fetch.BackendFactory = field(default=page_fetch._default_backend)


async def _hop(url: str, hosts: frozenset[str], net: Net, max_bytes: int) -> tuple[int, dict[str, str], bytes]:
    target = parse_target(url, frozenset({443}), keep_tracking=True)
    if target.scheme != "https" or target.host not in hosts:
        raise UrlRefused(f"{target.host} is not a host of this catalog")
    ip = (await public_ips(target.host, target.port, net.resolver))[0]
    url_obj = httpcore.URL(scheme=b"https", host=target.host.encode(), port=target.port, target=target.path.encode())
    headers = [(b"Host", target.netloc().encode()), (b"User-Agent", user_agent()), (b"Accept", b"*/*"), (b"Accept-Encoding", b"identity")]
    ext = {"timeout": {"connect": 8.0, "read": 30.0, "write": 8.0, "pool": 8.0}}
    async with httpcore.AsyncConnectionPool(ssl_context=tls_context(), max_connections=1, network_backend=net.backend(ip), retries=0) as pool:
        async with pool.stream("GET", url_obj, headers=headers, extensions=ext) as resp:
            head = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in resp.headers}
            if resp.status // 100 == 3:
                return resp.status, head, b""
            if resp.status in RETRY_STATUSES:
                return resp.status, head, b""
            if resp.status != 200:
                raise UrlRefused(f"the catalog answered HTTP {resp.status}")
            if head.get("content-encoding", "identity").lower() not in ("identity", ""):
                raise UrlRefused("compressed responses are not accepted")
            if head.get("content-length", "").isdigit() and int(head["content-length"]) > max_bytes:
                raise UrlRefused(f"the file is larger than {max_bytes // (1024 * 1024)} MB")
            chunks: list[bytes] = []
            size = 0
            async for chunk in resp.aiter_stream():
                size += len(chunk)
                if size > max_bytes:
                    raise UrlRefused(f"the file is larger than {max_bytes // (1024 * 1024)} MB")
                chunks.append(chunk)
            return resp.status, head, b"".join(chunks)


async def _retry_delay(status: int, head: dict[str, str], attempt: int) -> float:
    """Seconds to wait before retry number `attempt` + 1, or raise when retrying is pointless."""
    asked = retry_after_s(head)
    if asked is not None and asked > MAX_RETRY_AFTER_S:
        raise RateLimited(f"the catalog asks to wait {asked:.0f} s (HTTP {status}); try again later")
    if attempt >= MAX_RETRIES:
        if status == 429:
            raise RateLimited("the catalog is rate limiting us (HTTP 429); try again in a minute")
        raise UrlRefused(f"the catalog answered HTTP {status}")
    return asked if asked is not None else 1.5 * 2 ** attempt


async def get(url: str, hosts: frozenset[str], net: Net, *, max_bytes: int, total_s: float) -> bytes:
    """Body of `url`, paced per host, with 429 and 5xx retried at most twice. Raises UrlRefused (RateLimited for 429)."""
    current = url
    attempt = 0
    try:
        for _ in range(MAX_REDIRECTS + MAX_RETRIES + 1):
            await ratelimit.limiter_for(parse_target(current, frozenset({443}), keep_tracking=True).host).acquire()
            async with asyncio.timeout(total_s):
                status, head, body = await _hop(current, hosts, net, max_bytes)
            if status in RETRY_STATUSES:
                await ratelimit.pause(await _retry_delay(status, head, attempt))
                attempt += 1
            elif status // 100 != 3:
                return body
            elif not head.get("location"):
                raise UrlRefused(f"HTTP {status} redirect without a Location")
            else:
                current = urljoin(current, head["location"])
    except TimeoutError as e:
        raise UrlRefused("the catalog did not answer in time") from e
    except (httpcore.TimeoutException, httpcore.NetworkError, httpcore.ProtocolError, OSError) as e:
        raise UrlRefused(f"cannot reach the catalog: {type(e).__name__}") from e
    raise UrlRefused(f"more than {MAX_REDIRECTS} redirects")
