# backend/app/assets/web/license.py
"""Licence names from catalogs to SPDX ids, and the policy: which licences may be used."""

import os
import re

_CC = re.compile(r"^cc[- ]by(?P<nc>[- ]nc)?(?P<sa>[- ]sa)?(?P<nd>[- ]nd)?[- ](?P<ver>\d\.\d)(?:[- ](?P<port>[a-z]{2}))?$")
_PD = re.compile(r"^(pd|pdm|public domain|pd-[a-z0-9-]+|public domain mark.*)$")


def allow_nc() -> bool:
    return os.getenv("FRIDAY_ALLOW_NC_MODELS") == "1"


def normalize(raw: object) -> tuple[str | None, bool]:
    """(SPDX id or None when unknown, non-commercial flag). `CC BY-SA 2.1 jp` -> `CC-BY-SA-2.1-JP`; unknown or no-derivatives -> None."""
    text = " ".join(str(raw or "").lower().replace("_", " ").split())
    if text in ("cc0", "cc0-1.0", "cc0 1.0", "cc-zero", "cc zero"):
        return "CC0-1.0", False
    if _PD.fullmatch(text):
        return "PDM-1.0", False
    if text.startswith("ogl") or text.startswith("open government licence"):
        return "OGL-UK-3.0", False
    m = _CC.fullmatch(text)
    if not m or m["nd"]:
        return None, False
    parts = ["CC", "BY"] + (["NC"] if m["nc"] else []) + (["SA"] if m["sa"] else []) + [m["ver"]] + ([m["port"].upper()] if m["port"] else [])
    return "-".join(parts), bool(m["nc"])


def permitted(spdx: str | None, nc: bool, policy: list[str] | tuple[str, ...]) -> bool:
    """A licence is usable when it is in the source's policy; non-commercial ones only with FRIDAY_ALLOW_NC_MODELS=1."""
    if spdx is None:
        return False
    if nc:
        return allow_nc()
    return spdx in policy
