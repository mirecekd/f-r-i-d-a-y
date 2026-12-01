# backend/app/assets/web/set_tools.py
"""Tool web_model_set: find the parts of an assembly (a right arm, a hand) in ONE collection that shares a coordinate frame."""

from typing import TYPE_CHECKING, Any

from app.assets.web.set_place import place_set
from app.assets.web.sets import find_set
from app.assets.web.sets_logic import MAX_TERMS, SIDES
from app.voice.tools import Tool, ToolRegistry

if TYPE_CHECKING:
    from app.assets.web.tools import WebModels


async def web_model_set(a: dict[str, Any]) -> dict[str, Any]:
    terms, collection = a.get("query_terms"), a.get("collection")
    if not (isinstance(terms, list) and terms and all(isinstance(t, str) for t in terms)):
        return {"error": "query_terms must be a non-empty list of English part names, e.g. ['humerus', 'radius', 'ulna']"}
    if collection is not None and not isinstance(collection, str):
        return {"error": "collection must be a string such as 'BodyParts3D'"}
    side = a.get("side") or "right"
    if side not in SIDES:
        return {"error": f"side must be one of {list(SIDES)}"}
    try:
        limit = int(a.get("limit_per_term") or 2)
    except (TypeError, ValueError):
        return {"error": "limit_per_term must be a number"}
    return await find_set([t[:80] for t in terms[:MAX_TERMS]], collection, limit, side)


def register_set_tools(registry: ToolRegistry, web: "WebModels") -> None:
    registry.register(Tool(
        "web_model_set",
        "Find all parts of an anatomy assembly or any multi-part thing (for example the bones of a right arm) in ONE call, from one "
        "collection so the parts share a coordinate frame. query_terms are English part names (translate: humerus, radius, ulna, scapula, "
        "clavicle, carpal, hand). Returns the best hit per term with its side (BodyParts3D parts are right-side unless titled Left), "
        "same_frame, handles for web_model_place_set, the terms that do not exist (with `gaps`: build them as procedural extras) and a `mirror` offer when only the other side exists. Never build such things bone by bone.",
        {"type": "object", "properties": {
            "query_terms": {"type": "array", "items": {"type": "string"}, "description": "English part names, at most 12"},
            "collection": {"type": "string", "description": "optional collection marker, e.g. 'BodyParts3D'"},
            "side": {"type": "string", "enum": ["right", "left", "any"], "description": "preferred anatomical side, default right"},
            "limit_per_term": {"type": "integer", "description": "search depth per query form, default 2, at most 5"}}, "required": ["query_terms"]},
        web_model_set, long=True, scheduling="WHEN_IDLE"))
    registry.register(Tool(
        "web_model_place_set",
        "Place all parts found by web_model_set into the scene at once, with ONE shared scale and origin so they keep their relative size and "
        "position (a humerus stays longer than a clavicle and every bone sits where it belongs). The parts are parented to one group object "
        "so the whole set moves together. fit_total is the largest dimension of the WHOLE set in scene units (default 6); pos is the set centre. "
        "Parts missing from the frame (a radius, an ulna) can be added as approximate procedural `extras` between the anchors of real parts. "
        "Returns the parts with licence, size, triangle count, bbox and anchors (source units), the union box, the shared unit and origin, the side and same_frame. Mention the credits.",
        {"type": "object", "properties": {
            "handles": {"type": "array", "items": {"type": "string"}, "description": "handles from web_model_set, at most 12"},
            "fit_total": {"type": "number", "description": "largest dimension of the whole set in scene units, default 6"},
            "pos": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3, "description": "[x,y,z] centre, default origin"},
            "dry_run": {"type": "boolean", "description": "true: import and measure only (bbox, anchors, union box), place nothing; use it to choose extras"},
            "mirror": {"type": "string", "enum": ["x"], "description": "mirror the whole set left-right (use when only the other side exists)"},
            "label_prefix": {"type": "string", "description": "text put before each part label and used as the group label"},
            "color": {"type": "string", "description": "mesh colour such as '#e8dcc0'"},
            "extras": {"type": "array", "maxItems": 12, "description": "procedural stand-ins for parts that exist in no scan of this frame, in SOURCE units "
                       "(the same frame as bbox and anchors of the result): shape capsule (radius), tapered (radius to radius_to) or box (from and to are "
                       "opposite corners)", "items": {"type": "object", "properties": {
                           "id": {"type": "string"}, "shape": {"type": "string", "enum": ["capsule", "tapered", "box"]},
                           "from": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                           "to": {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3},
                           "radius": {"type": "number"}, "radius_to": {"type": "number"}, "label": {"type": "string"}, "color": {"type": "string"}},
                           "required": ["id", "shape", "from", "to"]}}}, "required": ["handles"]},
        lambda a: place_set(web, a), long=True, scheduling="WHEN_IDLE"))
