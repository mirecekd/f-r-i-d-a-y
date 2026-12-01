# backend/app/browse/guard.py
"""Navigation policy of one browse run: which hosts the browser may talk to (pure, no browser needed).

A request is allowed only when it is http(s) on an allowed port, its host is in FRIDAY_BROWSE_HOSTS or is a host the user
approved for this run, and every address behind the host name is public (reuses the page fetcher's SSRF checks).
"""

import os

from app.webpages.config import allowed_ports
from app.webpages.urlguard import Resolver, UrlRefused, ip_refusal, parse_target, public_ips, system_resolver

HOSTS_ENV = "FRIDAY_BROWSE_HOSTS"


def enabled() -> bool:
    return os.getenv("FRIDAY_BROWSE", "").strip().lower() in ("1", "true", "on", "yes")


def env_patterns() -> list[str]:
    """Entries of FRIDAY_BROWSE_HOSTS: `example.com` (exactly that host) or `*.example.com` (its subdomains, not the apex)."""
    return [p.strip().lower() for p in os.getenv(HOSTS_ENV, "").split(",") if p.strip()]


def host_matches(host: str, pattern: str) -> bool:
    if pattern.startswith("*."):
        return host.endswith(pattern[1:]) and len(host) > len(pattern) - 1
    return host == pattern


class NavigationGuard:
    """Decides every request of one run; `refusal(url)` is None when the request may go out."""

    def __init__(self, run_hosts: set[str], patterns: list[str] | None = None, resolver: Resolver = system_resolver):
        self.run_hosts = {h.lower() for h in run_hosts}
        self.patterns = env_patterns() if patterns is None else patterns
        self.resolver = resolver
        self.refused: list[str] = []  # distinct refusal messages, for the log and the run summary
        self._public: set[str] = set()

    def host_allowed(self, host: str) -> bool:
        host = host.lower()
        return host in self.run_hosts or any(host_matches(host, p) for p in self.patterns)

    async def refusal(self, url: str) -> str | None:
        try:
            target = parse_target(url, allowed_ports(), keep_tracking=True)
        except UrlRefused as e:
            return self._note(str(e))
        if not self.host_allowed(target.host):
            return self._note(f"host not allowed: {target.host}")
        if target.host not in self._public:
            try:
                await public_ips(target.host, target.port, self.resolver)
            except UrlRefused as e:
                return self._note(str(e))
            self._public.add(target.host)
        return None

    def _note(self, message: str) -> str:
        if message not in self.refused and len(self.refused) < 20:
            self.refused.append(message)
        return message


def start_host(url: object) -> str:
    """Host of a start URL, normalised like every other URL; raises UrlRefused (message is shown to the user)."""
    host = parse_target(url, allowed_ports(), keep_tracking=True).host
    if (host.replace(".", "").isdigit() or ":" in host) and (why := ip_refusal(host)):
        raise UrlRefused(why)
    return host
