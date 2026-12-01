# backend/app/files/preview/routes.py
"""GET /api/previews/<id>.png: the stored miniature of a file (strict id, nosniff, long cache)."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.files.preview.stored import PREVIEW_FILE_RE, preview_path

router = APIRouter()


@router.get("/api/previews/{filename}")
async def serve_preview(filename: str):
    m = PREVIEW_FILE_RE.fullmatch(filename)
    path = preview_path(m.group(1)) if m else None  # rebuilt from the validated group only
    if path is None or not path.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(path, media_type="image/png", headers={
        "X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=31536000, immutable",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    })
