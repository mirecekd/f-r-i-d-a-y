# backend/app/assets/route.py
"""GET /asset-models/<id>.<ext>: serves a cached model. Built-in models: the id must match a strict regex AND be in the index (glb).
Imported web models: the id must be `w` + 20 hex digits with a sidecar on disk and the extension must be the stored format. The file
path is built from the validated id only, never from the request path."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.assets import index
from app.assets.web import store

router = APIRouter()
HEADERS = {"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff"}


@router.get("/asset-models/{name}")
async def asset_model(name: str) -> FileResponse:
    stem, dot, ext = name.rpartition(".")
    if dot and ext in store.EXTENSIONS and store.WEB_ID_RE.fullmatch(stem):
        meta = store.read_meta(stem)
        if meta is None or meta["format"] != ext:
            raise HTTPException(404, "unknown model")
        return FileResponse(store.model_path(stem, ext), media_type=store.MEDIA_TYPES[ext], headers=HEADERS)
    asset = index.get(stem) if dot and ext == "glb" else None
    if asset is None:
        raise HTTPException(404, "unknown model")
    path = index.file_of(asset.id)
    if not path.is_file():
        raise HTTPException(404, "model not downloaded yet")
    return FileResponse(path, media_type="model/gltf-binary", headers=HEADERS)
