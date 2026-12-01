# backend/app/imaging/house.py
"""Collect plans (PDF, images) and photos, run ONE multi-source vision analysis, return the validated JSON."""

import asyncio
import io
import logging
import os
from collections.abc import Callable
from typing import Any

from PIL import Image

from app.agent import llm
from app.agent.catalog import catalog
from app.agent.llm import chat_litellm
from app.agent.llm_gemini import chat_gemini
from app.files import store as file_store
from app.imaging import plan_orient
from app.imaging.house_parse import parse_house, parse_refine
from app.imaging.house_prompt import ANALYSIS_PROMPT, REFINE_PROMPT, RETRY
from app.imaging.house_readings import read_twice
from app.imaging.plan_model import pick_plan_model
from app.vision import store
from app.vision.parse import AnalysisParseError

log = logging.getLogger("friday.imaging")
MAX_IMAGES = 8
MAX_PDFS = 3
MAX_PDF_BYTES = 15 * 1024 * 1024
TIMEOUT_S = 150.0  # seconds per vision call; FRIDAY_PLAN_TIMEOUT_S overrides it


def timeout_s() -> float:
    try:
        v = float(os.getenv("FRIDAY_PLAN_TIMEOUT_S", ""))
    except ValueError:
        return TIMEOUT_S
    return v if v > 0 else TIMEOUT_S


class SourceError(ValueError):
    """The given plans or photos cannot be used; the message is safe to show."""


def collect_sources(
    file_ids: Any, image_ids: Any, upright: dict[str, bytes] | None = None
) -> tuple[list[dict[str, Any]], list[str]]:
    """Content parts (labelled text + inline data) and the stored ids used. PDFs come from the files store, images from vision.

    `upright` maps an image id to the JPEG to send instead of the stored analysis copy (plans turned upright)."""
    files = file_ids if isinstance(file_ids, list) else []
    images = image_ids if isinstance(image_ids, list) else []
    if not files and not images:
        raise SourceError("give at least one plan (file_ids, PDF) or photo (image_ids)")
    if len(files) > MAX_PDFS or len(images) > MAX_IMAGES:
        raise SourceError(f"at most {MAX_PDFS} PDF plans and {MAX_IMAGES} images per call")
    parts: list[dict[str, Any]] = []
    used: list[str] = []
    for n, ref in enumerate(files, 1):
        meta = file_store.resolve(ref)
        if meta is None:
            raise SourceError(f"unknown file id {str(ref)[:40]!r}; call list_files")
        path = file_store.original_path(meta["id"])
        if meta["kind"] != "pdf" or path is None:
            raise SourceError(f"file {str(ref)[:40]!r} is not a PDF; give plans as PDF or image")
        if path.stat().st_size > MAX_PDF_BYTES:
            raise SourceError("a PDF plan is larger than 15 MB")
        parts += [{"type": "text", "text": f"Source P{n}: PDF document (plan or description)"},
                  llm.image_part(path.read_bytes(), "application/pdf")]
        used.append(meta["id"])
    for n, ref in enumerate(images, 1):
        meta = store.resolve(ref)
        if meta is None:
            raise SourceError(f"unknown image id {str(ref)[:40]!r}; call list_images")
        parts += [{"type": "text", "text": f"Source I{n}: image (floor plan, outside photo or inside photo - decide which)"},
                  llm.image_part((upright or {}).get(meta["id"]) or store.analysis_jpeg(meta["id"]), "image/jpeg")]
        used.append(meta["id"])
    return parts, used


async def pick_model(pinned: str, pdf: bool = False) -> str:
    """The vision model for plans (see plan_model): strongest Gemini 3.x by default; `pinned` only when FRIDAY_PLAN_MODEL=agent."""
    return await pick_plan_model(pinned, pdf)


async def ask_json(system: str, content: list[dict[str, Any]], model: str, parse: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    """One vision call with a strict JSON answer; an invalid reply is retried once with the reason."""
    messages: list[dict[str, Any]] = [{"role": "system", "content": system}, {"role": "user", "content": content}]
    for attempt in range(2):
        chat = chat_litellm if catalog.provider_of(model) == "litellm" else chat_gemini
        reply = (await asyncio.wait_for(chat(model, messages, []), timeout_s()))["text"]
        try:
            return parse(reply)
        except AnalysisParseError as e:
            log.info("house analysis reply invalid (%s)", e)
            if attempt == 1:
                raise
            messages += [{"role": "assistant", "content": reply or "(empty)"}, {"role": "user", "content": RETRY.format(why=e)}]
    raise AnalysisParseError("unreachable")


async def analyze_sources(file_ids: Any, image_ids: Any, notes: str, pinned: str) -> tuple[dict[str, Any], list[str], str]:
    """(analysis, source ids, model). PDFs go to Gemini only."""
    model = await pick_model(pinned, pdf=bool(file_ids))
    upright, rotations = await orient_plans(image_ids, model)
    parts, used = await asyncio.to_thread(collect_sources, file_ids, image_ids, upright)
    text = (notes or "").strip()[:2000]
    parts.insert(0, {"type": "text", "text": "User notes (context, may be in Czech): " + (text or "none")})
    if upright or file_ids:
        analysis, reading_notes = await read_twice(ask_json, ANALYSIS_PROMPT, parts, model, parse_house)
    else:
        analysis, reading_notes = await ask_json(ANALYSIS_PROMPT, parts, model, parse_house), []
    analysis["reading_notes"] = reading_notes
    analysis["rotations"] = rotations
    if upright:  # outline coordinates refer to the first upright plan image
        with Image.open(io.BytesIO(next(iter(upright.values())))) as im:
            analysis["image_size"] = im.size
    return analysis, used, model


def _is_photo(image_id: str) -> bool:
    meta = store.resolve(image_id)
    return meta is None or (meta.get("analysis") or {}).get("kind") == "photo"


async def orient_plans(image_ids: Any, model: str) -> tuple[dict[str, bytes], dict[str, int]]:
    """({image id: upright JPEG}, {image id: degrees clockwise}) for every given image that is not known to be a photo."""
    upright: dict[str, bytes] = {}
    rotations: dict[str, int] = {}
    for ref in image_ids if isinstance(image_ids, list) else []:
        meta = store.resolve(ref)
        if meta is None or _is_photo(meta["id"]):
            continue
        got = await plan_orient.oriented_plan(meta["id"], model, ask_json)
        upright[meta["id"]], rotations[meta["id"]] = got.jpeg, got.degrees
    return upright, rotations


async def analyze_for_refine(image_ids: Any, rooms: dict[str, str], notes: str, pinned: str) -> dict[str, Any]:
    parts, _ = await asyncio.to_thread(collect_sources, [], image_ids)
    parts.insert(0, {"type": "text", "text": "User notes: " + ((notes or "").strip()[:2000] or "none")})
    listing = "; ".join(f"{rid}: {name}" for rid, name in rooms.items())
    return await ask_json(REFINE_PROMPT.replace("{rooms}", listing), parts, await pick_model(pinned), parse_refine)
