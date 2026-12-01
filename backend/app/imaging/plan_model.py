# backend/app/imaging/plan_model.py
"""Which vision model reads floor plans and checks the result: FRIDAY_PLAN_MODEL, the `plan_model` pref, else the best Gemini 3.x."""

import os
import re

from app.agent import prefs
from app.agent.catalog import catalog
from app.vision.capability import FALLBACK_MODEL, is_vision_capable

AGENT = "agent"  # FRIDAY_PLAN_MODEL=agent: use the pinned agent model (images only)
MIN_GENERATION = 3
_GEMINI = re.compile(r"^gemini-(\d+)(?:\.(\d+))?-(pro|flash)(-preview)?(?:-|$)")


def configured() -> str:
    """The plan model asked for by the environment (first) or the pref; empty when neither is set."""
    return (os.getenv("FRIDAY_PLAN_MODEL") or prefs.plan_model() or "").strip()


def _rank(model_id: str) -> tuple[int, int, int, int] | None:
    """Sort key of a Gemini 3.x pro or flash id: pro before flash, newer first, stable before preview; None for others."""
    m = _GEMINI.match(model_id)
    if not m or int(m.group(1)) < MIN_GENERATION:
        return None
    return (int(m.group(3) == "pro"), int(m.group(1)), int(m.group(2) or 0), int(m.group(4) is None))


def best_gemini() -> str | None:
    """The strongest cataloged Gemini 3.x pro (else flash) model that sees images; None when the catalog has none."""
    ranked = [
        (rank, e["id"])
        for e in catalog.entries_for("gemini")
        if "agent" in e["roles"] and e.get("caps", {}).get("vision") and (rank := _rank(e["id"])) is not None
    ]
    return max(ranked)[1] if ranked else None


async def pick_plan_model(pinned: str, pdf: bool = False) -> str:
    """Model for plan reading. `pinned` is the agent model: it is used only when FRIDAY_PLAN_MODEL=agent, the model sees
    images and no PDF is involved (PDFs stay Gemini-only). A configured model id is used when it sees images (Gemini only
    for PDFs). Otherwise the strongest Gemini 3.x, else gemini-flash-latest."""
    if not catalog.entries_for("gemini"):
        await catalog.get()
    want = configured()
    if want == AGENT:
        want = "" if pdf else pinned
    if want:
        if catalog.provider_of(want) is None:
            await catalog.get()
        provider = catalog.provider_of(want)
        if provider == "gemini" or (provider == "litellm" and not pdf):
            if await is_vision_capable(want):
                return want
    return best_gemini() or FALLBACK_MODEL
