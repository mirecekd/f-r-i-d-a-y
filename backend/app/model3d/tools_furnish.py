# backend/app/model3d/tools_furnish.py
"""building_furnish: furnish the rooms of a stored building model by rule and rebuild it (one undo step)."""

from typing import Any

from app.imaging.plan_check import spec_io
from app.model3d.model import ModelError
from app.model3d.packs.building.furnish import furnish_spec
from app.model3d.packs.building.spec import BuildingSpecError
from app.model3d.session import ModelSession
from app.model3d.tools_edit import FRAME, M, add_tool
from app.voice.tools import ToolRegistry

ROOMS = {"type": "array", "items": {"type": "string"}, "description": "room ids or names to furnish; default all rooms"}
REPLACE = {"type": "boolean", "description": "replace furniture that rooms already have; default false (those rooms are left alone)"}


def register_furnish_tools(reg: ToolRegistry, s: ModelSession) -> None:
    async def furnish(a: dict[str, Any]) -> dict[str, Any]:
        try:
            model = s.load(a)
            spec, source_ids = spec_io.load_spec(s.store, model.id, model)
            raw = a.get("rooms")
            wanted = [r for r in raw if isinstance(r, str)] if isinstance(raw, list) else None
            new, res = furnish_spec(spec, wanted, a.get("replace") is True)
            if not res.items and not res.skipped:
                return {"ok": True, "model": model.id, "added": 0, "rooms": {}, "skipped": [], "hint": "nothing to furnish: rooms are furnished already or have no known type"}
            built = await reg.tools["pack_generate"].handler({"pack": "building", "spec": new, "model": model.id, "frame": a.get("frame", False)})
        except (ModelError, BuildingSpecError) as e:
            return {"error": str(e)[:300]}
        if "error" in built:
            return built
        spec_io.save_spec(s.store, model.id, new, source_ids)
        return {"ok": True, "model": model.id, "added": len(res.items), "rooms": {r: n for r, n in res.per_room.items() if n}, "skipped": res.skipped,
                "hint": "boxes only, placed by rule; tell the user which rooms got furniture and what did not fit"}

    add_tool(reg, "building_furnish",
             "Furnish the rooms of a building model automatically (kitchen, living room, bedroom, bathroom, wc, hallway, pantry; boxes placed against walls, "
             "clear of doors, windows and a 0.8 m walking path). Rooms that already have furniture are left alone unless replace is true. "
             "Returns the item count per room and the items that did not fit. One undo step.",
             {"model": M, "rooms": ROOMS, "replace": REPLACE, "frame": FRAME}, [], furnish)
