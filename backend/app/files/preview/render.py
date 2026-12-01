# backend/app/files/preview/render.py
"""preview_png(): a document-style miniature of a stored file as PNG bytes (Pillow only, deterministic)."""

import io
from typing import Any

from PIL import Image, ImageDraw

from app.files.preview.draw import BAR_COLOURS, BORDER, DEFAULT_BAR, INK, MUTED, SHEET, ascii_fold, fit, font
from app.files.preview.table import draw_grid, grid_of
from app.files.preview.text import draw_body

MAX_BYTES = 40 * 1024
BAR_H, TITLE_H, FOOT_H, PAD = 12, 18, 14, 10
GRID_KINDS = {"csv", "xlsx"}


def _footer(kind: str, meta: dict[str, Any]) -> str:
    info = meta.get("meta") or {}
    parts = [kind]
    if info.get("pages"):
        parts.append(f"{info['pages']} pages")
    rows = info.get("rows") or sum(int(s.get("rows") or 0) for s in info.get("sheets") or [] if isinstance(s, dict))
    if rows:
        parts.append(f"{rows} rows")
    return " - ".join(parts)


def _encode(img: Image.Image) -> bytes:
    """Smaller of the optimised RGB and the 64 colour palette PNG; the palette one when RGB is over the cap."""
    rgb = io.BytesIO()
    img.save(rgb, "PNG", optimize=True)
    pal = io.BytesIO()
    img.quantize(colors=64, dither=Image.Dither.NONE).save(pal, "PNG", optimize=True)
    best = min(rgb.getvalue(), pal.getvalue(), key=len)
    if len(best) > MAX_BYTES:
        small = io.BytesIO()
        img.quantize(colors=16, dither=Image.Dither.NONE).save(small, "PNG", optimize=True)
        best = small.getvalue()
    return best


def preview_png(kind: str, text: str, meta: dict[str, Any], width: int = 320, height: int = 220) -> bytes:
    """`meta` is the stored file metadata (name, title, meta, tables). The same input gives the same bytes."""
    img = Image.new("RGB", (width, height), SHEET)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, width - 1, height - 1), outline=BORDER)
    d.rectangle((1, 1, width - 2, BAR_H), fill=BAR_COLOURS.get(kind, DEFAULT_BAR))
    name = ascii_fold(str(meta.get("name") or meta.get("title") or "file")) or "file"
    d.text((PAD, BAR_H + 4), fit(name, font("bold", 11), width - 2 * PAD), font=font("bold", 11), fill=INK)
    top = BAR_H + TITLE_H + 6
    d.line((PAD, top - 3, width - PAD, top - 3), fill=BORDER)
    box = (PAD, top, width - 2 * PAD, height - top - FOOT_H - 4)
    if kind in GRID_KINDS:
        draw_grid(d, grid_of(meta, text), box)
    else:
        draw_body(d, kind, text, name, meta, box)
    d.text((PAD, height - FOOT_H - 1), fit(_footer(kind, meta), font("sans", 9), width - 2 * PAD), font=font("sans", 9), fill=MUTED)
    return _encode(img)
