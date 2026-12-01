# backend/app/assets/web/store.py
"""On-disk store of imported web models: <FRIDAY_DATA_DIR>/assets/web/<id>.<ext> plus the sidecar <id>.json with the credit data."""

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from app.assets.index import assets_dir

WEB_ID_RE = re.compile(r"^w[0-9a-f]{20}$")
EXTENSIONS = ("glb", "gltf", "stl", "obj", "ply")
MEDIA_TYPES = {"glb": "model/gltf-binary", "gltf": "model/gltf+json", "stl": "model/stl", "obj": "text/plain", "ply": "text/plain"}


def web_dir() -> Path:
    return assets_dir() / "web"


def web_id(handle: str) -> str:
    """Stable id of one catalog item (source + id): the same item is always the same file."""
    return "w" + hashlib.sha256(handle.encode("utf-8")).hexdigest()[:20]


def model_path(asset_id: str, ext: str) -> Path:
    """Callers pass only a validated id and a whitelisted extension; the name never comes from request text."""
    if not WEB_ID_RE.fullmatch(asset_id) or ext not in EXTENSIONS:
        raise ValueError("not a web model id or extension")
    return web_dir() / f"{asset_id}.{ext}"


def read_meta(asset_id: object) -> dict[str, Any] | None:
    """The sidecar of an imported model whose model file is present; None for anything else."""
    if not isinstance(asset_id, str) or not WEB_ID_RE.fullmatch(asset_id):
        return None
    try:
        meta = json.loads((web_dir() / f"{asset_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    ext = meta.get("format") if isinstance(meta, dict) else None
    if ext not in EXTENSIONS or not model_path(asset_id, ext).is_file():
        return None
    return meta


def write_atomic(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.part")
    try:
        tmp.write_bytes(body)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
