# backend/app/assets/web/tools.py
"""Tools web_model_search and web_model_place, and the credits of the imported models placed in this session."""

import re
from typing import Any

from app.assets.web import store
from app.assets.web.import_ import import_model
from app.assets.web.search import MAX_LIMIT, public, search_web
from app.assets.web.set_tools import register_set_tools
from app.scene import SceneError
from app.tools_friday.ctx import Ctx
from app.voice.tools import Tool, ToolRegistry
from app.webpages.urlguard import UrlRefused

MAX_FIT = 100.0
_VEC3 = {"type": "array", "items": {"type": "number"}, "minItems": 3, "maxItems": 3}
_GLTF = ("glb", "gltf")


def _num(v: object) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e9


def credit_line(meta: dict[str, Any]) -> str:
    return f"{meta['title']} by {meta['author']} ({meta['license']}), {meta['page_url']}"


def model_url(asset_id: str, ext: str) -> str:
    return f"/asset-models/{asset_id}.{ext}"


class WebModels:
    """Per connection: web models placed so far (for the credits list) and the two tools."""

    def __init__(self, ctx: Ctx) -> None:
        self.ctx = ctx
        self.placed: dict[str, dict[str, Any]] = {}

    def credits(self) -> list[dict[str, str]]:
        return [{"name": m["title"], "author": m["author"], "license": m["license"], "source_page": m["page_url"]} for m in self.placed.values()]

    def credit_lines(self) -> list[str]:
        return [credit_line(m) for m in self.placed.values()]

    async def search(self, a: dict[str, Any]) -> dict[str, Any]:
        query = a.get("query")
        if not isinstance(query, str) or not query.strip():
            return {"error": "query must be a non-empty English string"}
        try:
            limit = int(a.get("limit") or MAX_LIMIT)
        except (TypeError, ValueError):
            return {"error": "limit must be a number"}
        return public(await search_web(query.strip()[:200], limit=limit))

    async def place(self, a: dict[str, Any]) -> dict[str, Any]:
        ref = a.get("asset_id") or a.get("handle")
        pos, fit, label, color = a.get("pos"), a.get("fit", 1.0), a.get("label"), a.get("color")
        if pos is not None and not (isinstance(pos, list) and len(pos) == 3 and all(_num(x) for x in pos)):
            return {"error": "pos must be [x, y, z] numbers"}
        if not _num(fit) or not 0 < float(fit) <= MAX_FIT:
            return {"error": f"fit must be a number above 0 and at most {MAX_FIT:g}"}
        if any(v is not None and not isinstance(v, str) for v in (label, color)):
            return {"error": "label and color must be strings"}
        try:
            asset_id, meta, downloaded = await self._ensure(ref)
        except UrlRefused as e:
            return {"error": f"cannot get the model: {e}"}
        ext = meta["format"]
        obj: dict[str, Any] = {"id": self._object_id(asset_id), "kind": "gltf" if ext in _GLTF else "mesh",
                               "url": model_url(asset_id, ext), "fit": float(fit), "label": (label or meta["title"])[:200]}
        if ext not in _GLTF:
            obj["format"] = ext
            if color:
                obj["color"] = color
        if pos is not None:
            obj["pos"] = [float(x) for x in pos]
        ops = [{"op": "add", "obj": obj}]
        try:
            self.ctx.scene.apply(ops)
        except SceneError as e:
            return {"error": str(e)}
        await self.ctx.emit({"t": "scene", "ops": ops})
        self.placed[asset_id] = meta
        await self.ctx.emit({"t": "assets", "items": self.credits()})
        return {"ok": True, "object_id": obj["id"], "asset_id": asset_id, "downloaded": downloaded, "credit": credit_line(meta)}

    async def _ensure(self, ref: object) -> tuple[str, dict[str, Any], bool]:
        if isinstance(ref, str) and store.WEB_ID_RE.fullmatch(ref):
            if meta := store.read_meta(ref):
                return ref, meta, False
            raise UrlRefused("that imported model is not on disk; search again with web_model_search")
        if not isinstance(ref, str) or not ref:
            raise UrlRefused("give the handle from web_model_search (or an asset_id returned by an earlier place)")
        done = await import_model(ref)
        return done.asset_id, done.meta, done.downloaded

    def _object_id(self, asset_id: str) -> str:
        taken = {o["id"] for o in self.ctx.scene.objects()}
        base = re.sub(r"[^a-z0-9-]+", "-", asset_id)
        n = 1
        while f"{base}-{n}" in taken:
            n += 1
        return f"{base}-{n}"


def register_web_model_tools(registry: ToolRegistry, ctx: Ctx) -> WebModels:
    web = WebModels(ctx)
    registry.register(Tool(
        "web_model_search",
        "Search public web catalogs of free 3D models (currently Wikimedia Commons: anatomy bones from BodyParts3D and university scans, "
        "fossils, objects) when asset_find has no good model or the user wants something specific such as a human bone. The query MUST be "
        "English: translate it (humerus, radius, ulna, scapula, clavicle, femur, skull ...) and try 2 or 3 synonyms if nothing is found. "
        "Returns hits with title, author, licence, formats and a handle for web_model_place. Only usable licences are listed.",
        {"type": "object", "properties": {
            "query": {"type": "string", "description": "English search words, e.g. 'humerus', 'human skull'"},
            "limit": {"type": "integer", "description": "at most 8"}}, "required": ["query"]},
        web.search, long=True, scheduling="WHEN_IDLE"))
    registry.register(Tool(
        "web_model_place",
        "Download a model found by web_model_search (handle) and put it into the 3D scene as a labelled object; an asset_id from an "
        "earlier call reuses the stored file. fit is the longest side in scene units (default 1). Anatomy meshes are single-colour: pass "
        "color for them. Returns the credit line to mention to the user.",
        {"type": "object", "properties": {
            "handle": {"type": "string", "description": "handle from web_model_search"},
            "asset_id": {"type": "string", "description": "asset_id returned by an earlier web_model_place"},
            "pos": {**_VEC3, "description": "[x,y,z], default origin"},
            "fit": {"type": "number", "description": "longest side in scene units, default 1"},
            "label": {"type": "string"}, "color": {"type": "string", "description": "mesh colour such as '#e8dcc0'"}}},
        web.place, long=True, scheduling="WHEN_IDLE"))
    register_set_tools(registry, web)
    return web
