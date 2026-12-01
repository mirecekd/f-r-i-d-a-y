# backend/app/files/preview/stored.py
"""Write `<id>.preview.png` next to the stored file and mark the sidecar `preview_done`; never raises."""

import json
import logging
import re
from typing import Any

from app.files.preview.render import preview_png
from app.vision.store import ID_RE, uploads_dir

log = logging.getLogger("friday.preview")
PREVIEW_FILE_RE = re.compile(r"^([0-9a-f]{32})\.png$")


def preview_url(file_id: str) -> str:
    return f"/api/previews/{file_id}.png"


def preview_path(file_id: str):
    return uploads_dir() / f"{file_id}.preview.png"


def _mark_done(meta: dict[str, Any]) -> None:
    meta["preview_done"] = True
    path = uploads_dir() / f"{meta['id']}.file.json"
    if not path.is_file():
        return
    data = json.loads(path.read_text())
    data["preview_done"] = True
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False))
    tmp.replace(path)


def write_preview(meta: dict[str, Any], text: str) -> str | None:
    """Render and store the miniature; returns its URL, or None (logged) when anything fails."""
    try:
        if not ID_RE.match(str(meta.get("id"))):
            return None
        png = preview_png(str(meta.get("kind") or ""), text, meta)
        target = preview_path(meta["id"])
        tmp = target.with_suffix(".tmp")
        tmp.write_bytes(png)
        tmp.replace(target)
        _mark_done(meta)
        return preview_url(meta["id"])
    except Exception as e:
        log.warning("preview of %s failed: %s: %s", str(meta.get("id"))[:8], type(e).__name__, e)
        return None
