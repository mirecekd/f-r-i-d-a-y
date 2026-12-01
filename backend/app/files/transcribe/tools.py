# backend/app/files/transcribe/tools.py
"""The ocr_image and transcribe_audio model tools: the text is stored as a NEW .txt file linked to its source."""

import asyncio
from collections.abc import Callable
from typing import Any

from app.agent.llm import LlmError
from app.deck.names import resolve_stored
from app.files import store
from app.files.derived import find_derived, page, save_derived, split_name, unique_name
from app.files.tools import UNTRUSTED, find_file
from app.files.transcribe import audio, ocr
from app.vision import store as image_store
from app.voice.tools import Tool, ToolRegistry

OCR_IMAGE_MAX = 8 * 1024 * 1024  # a larger original is read from the 1600 px analysis copy
_OFFSET = {
    "offset": {
        "type": "integer",
        "description": "character offset into the stored text, default 0; use next_offset to continue",
    }
}
_FORCE = {"force": {"type": "boolean", "description": "run the model again even when a stored result exists"}}


def parts_reply(meta: dict[str, Any], source_id: str, text: str, offset: Any, **extra: Any) -> dict[str, Any]:
    try:
        start = max(0, int(offset or 0))
    except (TypeError, ValueError):
        return {"error": "offset must be a non-negative integer"}
    window = page(text, start)
    body = f'<file-content name="{meta["id"]}" offset="{start}">\n{window.pop("text")}\n</file-content>'
    return {
        "ok": True,
        "file_id": meta["id"],
        "name": meta["name"],
        "source_id": source_id,
        **window,
        "content": body,
        "untrusted": UNTRUSTED,
        **extra,
    }


async def reuse(source_id: str, provenance: str, args: dict[str, Any], **extra: Any) -> dict[str, Any] | None:
    """The reply for an earlier stored result of the same kind (no new model call), unless `force` is set."""
    done = None if args.get("force") else find_derived(source_id, provenance)
    if done is None:
        return None
    text = await asyncio.to_thread(store.text_of, done["id"])
    return parts_reply(
        done,
        source_id,
        text,
        args.get("offset"),
        reused=True,
        **({"uncertain": bool(done.get("uncertain"))} if provenance == "ocr" else {}),
        **extra,
    )


def register_transcribe_tools(registry: ToolRegistry, model_for: Callable[[], str]) -> None:
    async def ocr_image(args: dict[str, Any]) -> dict[str, Any]:
        ref = args.get("ref")
        wanted = args.get("image_id") or args.get("file_id") or (ref.get("id") if isinstance(ref, dict) else None)
        image, error = resolve_stored(wanted, "image", image_store.resolve)
        if image is None:
            return {"error": error or "unknown image_id; call list_images (or deck_find with the file name)"}
        if (earlier := await reuse(image["id"], "ocr", args)) is not None:
            return earlier
        folder = image_store.uploads_dir()
        if image.get("ext") not in ("jpg", "png", "webp", "gif"):
            return {"error": "the stored image has an unsupported type"}
        path = folder / f"{image['id']}.{image['ext']}"
        mime = image["mime"]
        if image.get("bytes", 0) > OCR_IMAGE_MAX:
            path, mime = folder / f"{image['id']}.analysis.jpg", "image/jpeg"
        lang = args.get("lang") if isinstance(args.get("lang"), str) else None
        try:
            data = await asyncio.to_thread(path.read_bytes)
            model, text, uncertain = await ocr.transcribe_image(data, mime, lang, model_for())
        except (LlmError, OSError) as e:
            return {"error": f"ocr failed: {type(e).__name__}: {e}"[:300]}
        if not text:
            return {"ok": True, "image_id": image["id"], "text_found": False, "content": "", "untrusted": UNTRUSTED}
        name = unique_name(split_name(image["name"])[0], "-ocr", "txt")
        saved = await asyncio.to_thread(
            save_derived,
            text.encode("utf-8"),
            name,
            "ocr",
            image["id"],
            f"text read from image {image['name']} (source image {image['id']}) by {model}",
            uncertain=uncertain,
        )
        return parts_reply(
            saved,
            image["id"],
            saved_text(saved, text),
            args.get("offset"),
            uncertain=uncertain,
            model=model,
            **(
                {"warning": "the reply looks like a description, not a transcription; verify against the image"}
                if uncertain
                else {}
            ),
        )

    async def transcribe_audio(args: dict[str, Any]) -> dict[str, Any]:
        meta, error = find_file(args)
        if meta is None:
            return {"error": error}
        if meta["kind"] != "audio":
            return {"error": f"transcribe_audio reads audio files (mp3, wav, flac, ogg, m4a, opus), not {meta['kind']}"}
        if (earlier := await reuse(meta["id"], "transcript", args)) is not None:
            return earlier
        path = store.original_path(meta["id"])
        if path is None:
            return {"error": "the audio file is missing on disk"}
        language = args.get("language") if isinstance(args.get("language"), str) else None
        try:
            raw = await asyncio.to_thread(path.read_bytes)
            model, text = await audio.transcribe_bytes(raw, audio.audio_mime(raw), language, model_for())
        except audio.AudioRefused as e:
            return {"error": str(e)}
        except LlmError as e:
            return {"error": f"transcription failed: {e}"[:300]}
        if not text:
            return {"ok": True, "file_id": meta["id"], "speech_found": False, "content": "", "untrusted": UNTRUSTED}
        name = unique_name(split_name(meta["name"])[0], "-transcript", "txt")
        saved = await asyncio.to_thread(
            save_derived,
            text.encode("utf-8"),
            name,
            "transcript",
            meta["id"],
            f"transcript of {meta['name']} (source audio {meta['id']}) by {model}",
        )
        return parts_reply(saved, meta["id"], saved_text(saved, text), args.get("offset"), model=model)

    registry.register(
        Tool(
            "ocr_image",
            "Read the text in an uploaded IMAGE (photo of a page, screenshot, sign, table) exactly as written, with line breaks "
            "and Markdown tables, unreadable parts as [?], nothing translated. The text is stored as a new .txt file next to the "
            "image and returned in parts of 6000 characters (pass offset=next_offset for more). `uncertain: true` means the model "
            "described the image instead of transcribing it: check before trusting. PDF pages are not images: use read_file.",
            {
                "type": "object",
                "properties": {
                    "image_id": {
                        "type": "string",
                        "description": "id from list_images or the image_ready event; a file NAME works too",
                    },
                    "lang": {"type": "string", "description": "optional language hint of the text, e.g. 'cs'"},
                    **_OFFSET,
                    **_FORCE,
                },
            },
            ocr_image,
            long=True,
            scheduling="WHEN_IDLE",
        )
    )
    registry.register(
        Tool(
            "transcribe_audio",
            "Transcribe an uploaded AUDIO file (mp3, wav, flac, ogg, m4a, opus; not video) with [mm:ss] timestamps per paragraph; "
            "speaker labels only for clearly different voices. Limits: 30 minutes and 25 MB. The transcript is stored as a new "
            ".txt file and returned in parts of 6000 characters (pass offset=next_offset for more). Slow: it runs in the background.",
            {
                "type": "object",
                "properties": {
                    "file_id": {
                        "type": "string",
                        "description": "id from list_files (8+ char prefix works) or the file name",
                    },
                    "language": {
                        "type": "string",
                        "description": "optional spoken language, e.g. 'cs'; auto-detected otherwise",
                    },
                    **_OFFSET,
                    **_FORCE,
                },
                "required": ["file_id"],
            },
            transcribe_audio,
            long=True,
            scheduling="WHEN_IDLE",
        )
    )


def saved_text(saved: dict[str, Any], fallback: str) -> str:
    """The text as stored (cleaned of control characters), read back from the store."""
    try:
        return store.text_of(saved["id"])
    except OSError:
        return fallback
