# backend/app/recordings.py
"""POST/GET /api/recordings: guided gesture-probe recordings (landmarks only, never images) saved to <FRIDAY_DATA_DIR>/recordings/
so the assistant can read them at once. Same-origin only; strict validation; at most 60 files are kept."""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request

from app.recordings_validate import Invalid, validate

router = APIRouter()
MAX_BODY = 2 * 1024 * 1024
MAX_FILES = 60
LIST_LIMIT = 20


def recordings_dir() -> Path:
    return Path(os.getenv("FRIDAY_DATA_DIR", "/srv/data")) / "recordings"


def _check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is not None and urlparse(origin).netloc != request.headers.get("host"):
        raise HTTPException(403, "cross-origin request refused")


async def _read_body(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > MAX_BODY:
        raise HTTPException(413, "recording too large")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_BODY:
            raise HTTPException(413, "recording too large")
    return bytes(data)


def _unique_path(folder: Path, scenario: str) -> Path:
    stem = f"{scenario}-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    path, n = folder / f"{stem}.json", 1
    while path.exists():
        n += 1
        path = folder / f"{stem}-{n}.json"
    return path


def _prune(folder: Path) -> None:
    files = sorted(folder.glob("*.json"), key=lambda p: (p.stat().st_mtime_ns, p.name))
    for old in files[: max(0, len(files) - MAX_FILES)]:
        old.unlink(missing_ok=True)


def _store(clean: dict[str, Any]) -> tuple[Path, int]:
    folder = recordings_dir()
    folder.mkdir(parents=True, exist_ok=True)
    path = _unique_path(folder, clean["scenario"])
    data = json.dumps({"format": "friday-gesture-probe", "version": 1, **clean}, separators=(",", ":")).encode()
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    _prune(folder)
    return path, len(data)


@router.post("/api/recordings")
async def upload_recording(request: Request) -> dict[str, Any]:
    _check_origin(request)
    raw = await _read_body(request)
    try:
        clean = validate(json.loads(raw))
    except (ValueError, RecursionError) as e:
        raise HTTPException(400, str(e) if isinstance(e, Invalid) else "body is not valid JSON") from e
    path, size = _store(clean)
    return {"ok": True, "name": path.name, "frames": len(clean["frames"]), "bytes": size}


@router.get("/api/recordings")
async def list_recordings() -> dict[str, Any]:
    folder = recordings_dir()
    files = sorted(folder.glob("*.json"), key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True) if folder.is_dir() else []
    return {"recordings": [{"name": p.name, "bytes": p.stat().st_size} for p in files[:LIST_LIMIT]]}
