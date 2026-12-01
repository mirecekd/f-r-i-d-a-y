# backend/app/scene_move.py
"""Browser message {t:'scene_move', id, pos}: the final position of an object dragged with the mouse or a hand grab."""

import math
from typing import Any

from app.scene_schema import SceneError

MAX_COORD = 1000.0
KIND = "scene_move"
FIXED_PREFIX = "ws:"  # platform and ring of a workshop stage never move


def check_move(scene: Any, msg: dict[str, Any]) -> tuple[str, list[float]]:
    """Validated (id, pos) of a scene_move message; SceneError when the request makes no sense."""
    oid, pos = msg.get("id"), msg.get("pos")
    if not isinstance(oid, str) or not oid:
        raise SceneError("id must be a non-empty string")
    if not (isinstance(pos, list) and len(pos) == 3 and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and abs(v) < MAX_COORD for v in pos)):
        raise SceneError(f"pos must be three finite numbers with |value| < {MAX_COORD:g}")
    if oid.startswith(FIXED_PREFIX):
        raise SceneError("workshop stage objects cannot be moved")
    obj = next((o for o in scene.objects() if o["id"] == oid), None)
    if obj is None:
        raise SceneError(f"unknown object id {oid!r}")
    if obj.get("kind") == "link":
        raise SceneError("a link follows its ends and cannot be moved")
    if obj.get("parent"):
        raise SceneError("only top-level objects can be moved; move the group instead")
    return oid, [round(float(v), 3) for v in pos]


async def handle_scene_move(emit: Any, agent: Any, msg: dict[str, Any]) -> None:
    """Store the new position and journal it as one undo step. Silent on success (the client already shows it)."""
    scene = agent.vision.ctx.scene
    try:
        oid, pos = check_move(scene, msg)
        before = {o["id"]: dict(o) for o in scene.objects()}
        scene.apply([{"op": "set", "id": oid, "props": {"pos": pos}}])
        agent.undo.record(before, {o["id"]: dict(o) for o in scene.objects()})
    except SceneError as e:
        await emit({"t": "error", "message": f"{KIND}: {e}"})
