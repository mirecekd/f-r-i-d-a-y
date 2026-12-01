# backend/app/imaging/plan_orient.py
"""Find out how far a scanned plan is turned and make it upright before it is read (the stored original stays untouched)."""

import asyncio
import io
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any, NamedTuple

from PIL import Image

from app.agent import llm
from app.imaging.plan_orient_text import ROTATIONS, TRANSPOSE, decide, local_axis, text_orientation_scores
from app.imaging.plan_orient_vote import PROMPT, VOTES, grid_jpeg, majority, parse_cell
from app.vision import store
from app.vision.parse import AnalysisParseError

log = logging.getLogger("friday.imaging")
AskJson = Callable[[str, list[dict[str, Any]], str, Callable[[str], dict[str, Any]]], Awaitable[dict[str, Any]]]


class Oriented(NamedTuple):
    jpeg: bytes
    degrees: int
    note: str | None
    record: dict[str, Any]


def rotate_jpeg(data: bytes, degrees: int) -> bytes:
    """`data` turned clockwise by 0, 90, 180 or 270 degrees (JPEG in, JPEG out; 0 returns the bytes unchanged)."""
    if degrees not in ROTATIONS:
        raise ValueError(f"rotation must be one of {ROTATIONS}, got {degrees}")
    if degrees == 0:
        return data
    with Image.open(io.BytesIO(data)) as im:
        out = io.BytesIO()
        im.convert("RGB").transpose(TRANSPOSE[degrees]).save(out, "JPEG", quality=85)
    return out.getvalue()


def _cache_path(image_id: str):
    if not store.ID_RE.match(image_id):
        raise ValueError("not a stored image id")
    return store.uploads_dir() / f"{image_id}.orient"


def _cached(image_id: str) -> dict[str, Any] | None:
    """The remembered vote record {degrees, how, votes, scores}; a bare number from an older version counts as a record too."""
    try:
        text = _cache_path(image_id).read_text().strip()
        raw = json.loads(text)
    except (OSError, ValueError):
        return None
    record = raw if isinstance(raw, dict) else {"degrees": raw, "how": "remembered", "votes": []}
    return record if record.get("degrees") in ROTATIONS else None


def _remember(image_id: str, record: dict[str, Any]) -> None:
    try:
        _cache_path(image_id).write_text(json.dumps(record))
    except (OSError, ValueError) as e:
        log.warning("plan orientation not remembered: %s", type(e).__name__)


async def _votes(jpeg: bytes, model: str, ask_json: AskJson) -> tuple[list[dict[str, Any]], int]:
    """(valid votes, failed calls): VOTES parallel calls on the same 2 x 2 grid of rotated thumbnails."""
    grid = await asyncio.to_thread(grid_jpeg, jpeg)
    content = [{"type": "text", "text": "Floor plan, four turns:"}, llm.image_part(grid, "image/jpeg")]
    got = await asyncio.gather(*(ask_json(PROMPT, content, model, parse_cell) for _ in range(VOTES)), return_exceptions=True)
    good = [g for g in got if isinstance(g, dict)]
    for g in got:
        if isinstance(g, BaseException) and not isinstance(g, (llm.LlmError, AnalysisParseError, TimeoutError, OSError)):
            raise g
    return good, len(got) - len(good)


def _scores(jpeg: bytes) -> dict[int, float]:
    with Image.open(io.BytesIO(jpeg)) as im:
        return text_orientation_scores(im)


async def oriented_plan(image_id: str, model: str, ask_json: AskJson) -> Oriented:
    """The upright analysis JPEG of a stored image. The first time: VOTES vision calls on a grid of the four turns plus a local
    ink check (plan_orient_text); the vote record is remembered next to the image. When every vision call fails the local ink
    axis is used (else 0 degrees), with a note, and nothing is remembered."""
    jpeg = await asyncio.to_thread(store.analysis_jpeg, image_id)
    record = _cached(image_id)
    note = None
    if record is None:
        axis_scores = await asyncio.to_thread(_scores, jpeg)
        axis = local_axis(axis_scores)
        votes, failed = await _votes(jpeg, model, ask_json)
        degrees, how = decide(majority(votes), axis)
        record = {"degrees": degrees, "how": how, "votes": votes, "failed_calls": failed, "ink_axis": axis,
                  "ink_scores": {str(k): round(v, 5) for k, v in axis_scores.items()}}
        if votes:
            await asyncio.to_thread(_remember, image_id, record)
        else:
            log.warning("plan orientation: no vision vote")
            note = f"orientation vision check failed ({failed} call(s)); {how}"
    degrees = int(record["degrees"])
    if degrees and note is None:
        note = f"the plan was rotated {degrees} degrees clockwise so that its text reads upright ({record['how']})"
    return Oriented(await asyncio.to_thread(rotate_jpeg, jpeg, degrees), degrees, note, record)
