# backend/app/imaging/generate.py
"""generate_picture: a 2D image from a text description (Gemini), stored as a derived upload and put on the desk."""

import asyncio
from typing import Any

from app.entities.make import add_entity
from app.imaging.edit import save_derived
from app.imaging.gemini_image import ImagingError, generate_image
from app.imaging.prompts import ASPECTS, generate_prompt
from app.tools_friday.ctx import Ctx
from app.vision import store
from app.vision.upload import ready_payload

MAX_PROMPT = 1500
MAX_STYLE = 200


def check_generate(prompt: Any, style: Any, aspect: Any) -> tuple[str, str, str]:
    """The trimmed prompt, style and aspect ratio; ImagingError for anything the user must fix."""
    text = str(prompt or "").strip()
    if not text:
        raise ImagingError("prompt is empty: describe the picture to make")
    if len(text) > MAX_PROMPT:
        raise ImagingError(f"prompt is longer than {MAX_PROMPT} characters")
    look = str(style or "").strip()
    if len(look) > MAX_STYLE:
        raise ImagingError(f"style is longer than {MAX_STYLE} characters")
    ratio = str(aspect or "1:1").strip()
    if ratio not in ASPECTS:
        raise ImagingError(f"unknown aspect {ratio!r}; use one of {', '.join(ASPECTS)}")
    return text, look, ratio


async def generate_picture(ctx: Ctx, prompt: Any, style: Any = None, aspect: Any = None, place: bool = True) -> dict[str, Any]:
    """Create a NEW image from text; it lands in the deck and emits image_ready, and goes on the desk when `place`."""
    try:
        text, look, ratio = check_generate(prompt, style, aspect)
        used, data, mime = await generate_image([], generate_prompt(text, look, ratio), None, ratio)
        provenance = {"derived_from": [], "instruction": text, "operation": "generate", "model": used}
        meta = await asyncio.to_thread(save_derived, data, mime, "generated", provenance)
    except ImagingError as e:
        return {"error": str(e)}
    except OSError as e:
        return {"error": f"image files could not be read or written: {type(e).__name__}"}
    await ctx.emit({"t": "image_ready", **ready_payload(meta), "derived": provenance})
    placed = False
    if place:
        shown = await add_entity(ctx.scene, ctx.emit, **store.entity_args(meta))
        placed = "error" not in shown
    return {"ok": True, "image_id": meta["id"], "url": store.url_of(meta), "placed": placed, "model": used,
            "bytes": meta["bytes"], "note": "AI-generated picture; it is stored as a new image"}
