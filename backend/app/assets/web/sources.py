# backend/app/assets/web/sources.py
"""The list of web catalogs (sources.json): configuration only."""

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

SOURCES_FILE = Path(__file__).with_name("sources.json")


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    adapter: str | None
    enabled: bool
    needs_key_env: str | None
    hosts: frozenset[str]
    search_url: str
    license_policy: tuple[str, ...]
    rate_limit_s: float
    formats: tuple[str, ...]

    def active(self) -> bool:
        """Enabled in the file, has an adapter, and its key variable (when it needs one) is set."""
        return self.enabled and self.adapter is not None and (not self.needs_key_env or bool(os.getenv(self.needs_key_env)))


@lru_cache(maxsize=1)
def load_sources() -> dict[str, Source]:
    try:
        doc = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
        default_policy = tuple(doc["default_license_policy"])
        return {s["id"]: Source(
            id=s["id"], name=s["name"], adapter=s["adapter"], enabled=bool(s["enabled"]), needs_key_env=s["needs_key_env"],
            hosts=frozenset(s["hosts"]), search_url=s["search"]["url"], formats=tuple(s["formats"]),
            license_policy=tuple(s.get("license_policy") or default_policy), rate_limit_s=float(s["rate_limit_s"]),
        ) for s in doc["sources"]}
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise RuntimeError(f"{SOURCES_FILE.name} is unreadable: {type(e).__name__}: {e}") from e


def active_sources(only: list[str] | None = None) -> list[Source]:
    return [s for s in load_sources().values() if s.active() and (not only or s.id in only)]
