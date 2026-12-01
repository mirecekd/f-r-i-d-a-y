# backend/app/imaging/plan_check/loop.py
"""refine_from_plan: render, overlay, compare, correct the spec, rebuild (one undo step per round), at most 3 rounds."""

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from app.agent.llm import LlmError
from app.deck import desk
from app.imaging import house, plan_orient
from app.imaging.plan_check import spec_io
from app.imaging.plan_check.compare import compare
from app.imaging.plan_check.corrections import apply_defects, apply_scale
from app.imaging.plan_check.overlay import overlay
from app.imaging.plan_check.render import plan_png
from app.model3d.model import ModelError
from app.model3d.session import ModelSession
from app.vision import store
from app.vision.images import ImageRejected
from app.vision.parse import AnalysisParseError
from app.vision.upload import ingest
from app.voice.tools import ToolRegistry

log = logging.getLogger("friday.imaging")
MAX_ROUNDS = 3
DEFAULT_ROUNDS = 2
_VISION_FAIL = (LlmError, AnalysisParseError, TimeoutError, OSError)


def source_plan(source_ids: list[str]) -> tuple[bytes, str] | None:
    """(JPEG bytes, image id) of the first source image the analysis called a floor plan, else the first stored image."""
    metas = [m for ref in source_ids if (m := store.resolve(ref))]
    pick = next((m for m in metas if (m.get("analysis") or {}).get("kind") == "floorplan"), metas[0] if metas else None)
    return (store.analysis_jpeg(pick["id"]), pick["id"]) if pick else None


async def _publish(source: bytes, spec: dict[str, Any]) -> str | None:
    """Store the overlay of the current spec as an upload and put it on the desk; None when that fails."""
    try:
        sheet = await asyncio.to_thread(lambda: overlay(source, plan_png(spec)))
        meta = await ingest(sheet, "plan-check.jpg", "image/jpeg")
        await desk.announce_and_place(
            {
                "t": "image_ready",
                "id": meta["id"],
                "url": store.url_of(meta),
                "w": meta["w"],
                "h": meta["h"],
                "exif": meta["exif"],
            },
            store.entity_args(meta),
        )
        return meta["id"]
    except (ImageRejected, OSError, ValueError) as e:
        log.warning("plan check overlay not stored: %s", type(e).__name__)
        return None


async def refine_from_plan(
    registry: ToolRegistry,
    models: ModelSession,
    model_id: str,
    source_ids: list[str],
    model_for: Callable[[], str],
    rounds: int = DEFAULT_ROUNDS,
) -> dict[str, Any]:
    """{ok, rounds, verdicts, applied, dropped, stopped, overlay_id} or {error}. A failed vision call leaves the model as it was."""
    found = await asyncio.to_thread(source_plan, source_ids)
    if found is None:
        return {"error": "no plan image to compare with; give image_ids of the plan"}
    upright = await plan_orient.oriented_plan(found[1], await house.pick_model(model_for()), house.ask_json)
    source = upright.jpeg  # the same upright image the analysis was read from
    try:
        model = models.store.load(model_id)
        spec, _ = spec_io.load_spec(models.store, model_id, model)
    except (ModelError, ValueError) as e:
        return {"error": f"model '{model_id}' is not a building model: {e}"[:300]}
    limit = max(1, min(int(rounds), MAX_ROUNDS))
    verdicts: list[str] = []
    applied: list[dict[str, str]] = []
    dropped: list[str] = []
    done, stopped = 0, "rounds used"
    for _ in range(limit):
        try:
            result = await compare(source, await asyncio.to_thread(plan_png, spec), spec, model_for, "image/jpeg")
        except _VISION_FAIL as e:
            stopped = f"vision call failed: {type(e).__name__}"
            break
        verdicts.append(result["verdict"])
        if result["verdict"] == "good":
            stopped = "verdict good"
            break
        new, ok, bad = apply_defects(spec, result["defects"])
        new, scaled = apply_scale(new, result["dimensions"])
        ok += [scaled] if scaled else []
        dropped += bad + [f"unknown room id {i}" for i in result["unknown"]]
        if not ok:
            stopped = "no valid correction"
            break
        built = await registry.tools["pack_generate"].handler({"pack": "building", "spec": new, "model": model_id})
        if "error" in built:
            dropped.append(f"rebuild failed: {built['error']}"[:200])
            stopped = "rebuild failed"
            break
        spec, done = new, done + 1
        applied += ok
        spec_io.save_spec(models.store, model_id, spec, source_ids)
    return {
        "ok": True,
        "rounds": done,
        "verdicts": verdicts,
        "applied": applied,
        "dropped": dropped[:20],
        "stopped": stopped,
        "overlay_id": await _publish(source, spec),
        "rotation_degrees": upright.degrees,
        "note": "the overlay is a rough alignment; the checks are a vision model's opinion, not a measurement",
    }
