# backend/app/imaging/plan_check/tools.py
"""The plan_check tool: compare a building model with its source plan again and correct it."""

from collections.abc import Callable
from typing import Any

from app.imaging.plan_check import spec_io
from app.imaging.plan_check.loop import DEFAULT_ROUNDS, MAX_ROUNDS, refine_from_plan
from app.model3d.model import ModelError
from app.model3d.session import ModelSession
from app.voice.tools import Tool, ToolRegistry

DESCRIPTION = (
    "Look at the building model next to the plan it was made from and correct it: renders the model top-down, overlays it on the "
    "plan image, asks a vision model for defects (room position, shape, size, openings, scale from printed dimensions), applies the "
    "valid corrections (one undo step per round) and shows the overlay image on the desk. Rounds default 2, at most 3. Use when the "
    "user says the house looks wrong. The result is a vision model's opinion, not a measurement. Takes up to two minutes."
)


def register_plan_check(registry: ToolRegistry, models: ModelSession, model_for: Callable[[], str]) -> None:
    async def plan_check(args: dict[str, Any]) -> dict[str, Any]:
        model_id = str(args.get("model_id") or "house")
        try:
            model = models.store.load(model_id)
        except ModelError as e:
            return {"error": str(e)[:300]}
        _, source_ids = spec_io.load_spec(models.store, model_id, model)
        raw = args.get("image_ids")
        ids = [i for i in raw if isinstance(i, str)] if isinstance(raw, list) and raw else source_ids
        if not ids:
            return {"error": "the plan image of this model is unknown; pass image_ids with the plan"}
        rounds = args.get("rounds")
        return await refine_from_plan(registry, models, model_id, ids, model_for,
                                      int(rounds) if isinstance(rounds, (int, float)) and not isinstance(rounds, bool) else DEFAULT_ROUNDS)

    registry.register(Tool(
        "plan_check", DESCRIPTION,
        {"type": "object", "properties": {"model_id": {"type": "string", "description": "default 'house'"},
                                          "rounds": {"type": "integer", "minimum": 1, "maximum": MAX_ROUNDS},
                                          "image_ids": {"type": "array", "items": {"type": "string"},
                                                        "description": "the plan image; default the one the model was built from"}}},
        plan_check, long=True, scheduling="WHEN_IDLE",
    ))
