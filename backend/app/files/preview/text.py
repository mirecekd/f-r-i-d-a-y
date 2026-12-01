# backend/app/files/preview/text.py
"""Draw the text body of a miniature: wrapped prose, monospace code and listings, an audio waveform."""

import hashlib
from typing import Any

from PIL import ImageDraw

from app.files.preview.draw import INK, MUTED, ascii_fold, fit, font, wrap
from app.files.preview.pdf import first_page

MONO_KINDS = {"code", "json", "yaml", "toml", "xml", "html", "zip"}
WAVE_KINDS = {"audio", "video"}
MAX_LINES = 14
MAX_CHARS = 4000  # the miniature shows ~14 lines; the rest of a large text is never looked at
MAX_LINE_CHARS = 120  # code lines are cut to the width anyway
MAX_PROSE_CHARS = 1000  # about 14 wrapped lines of one paragraph
LINE_H = 11
PAGE_KINDS = {"pdf"}


def body_text(kind: str, text: str) -> str:
    return first_page(text) if kind in PAGE_KINDS else text


def draw_prose(d: ImageDraw.ImageDraw, text: str, box: tuple[int, int, int, int]) -> None:
    """Wrapped ~9 px text; a line starting with '#' is a heading and drawn bold."""
    x, y, w, h = box
    plain, bold = font("sans", 9), font("bold", 9)
    lines: list[tuple[str, bool]] = []
    for raw in text[:MAX_CHARS].split("\n"):
        line = ascii_fold(raw[:MAX_PROSE_CHARS]).strip()
        if not line:
            continue
        heading = line.startswith("#")
        face = bold if heading else plain
        for part in wrap(line.lstrip("# "), face, w):
            lines.append((part, heading))
        if len(lines) >= MAX_LINES:
            break
    for part, heading in lines[: min(MAX_LINES, h // LINE_H)]:
        d.text((x, y), part, font=bold if heading else plain, fill=INK)
        y += LINE_H


def draw_mono(d: ImageDraw.ImageDraw, text: str, box: tuple[int, int, int, int]) -> None:
    """Monospace lines with the indentation kept (tabs become four spaces); long lines are cut."""
    x, y, w, h = box
    face = font("mono", 8)
    shown = 0
    for raw in text[:MAX_CHARS].split("\n"):
        if not raw.strip():
            continue
        d.text((x, y), fit(ascii_fold(raw[:MAX_LINE_CHARS].expandtabs(4).rstrip()), face, w), font=face, fill=INK)
        y += LINE_H
        shown += 1
        if shown >= min(MAX_LINES, h // LINE_H):
            break


def draw_wave(d: ImageDraw.ImageDraw, seed: str, box: tuple[int, int, int, int]) -> None:
    """Centered bars; the heights come from a hash of the file name, so the same file always looks the same."""
    x, y, w, h = box
    digest = hashlib.sha256(seed.encode()).digest()
    mid = y + h // 2
    for i in range(w // 5):
        amp = 4 + (digest[i % 32] ^ digest[(i * 7 + 3) % 32]) % max(h // 2 - 6, 8)
        d.rectangle((x + i * 5, mid - amp, x + i * 5 + 2, mid + amp), fill=MUTED)


def draw_body(d: ImageDraw.ImageDraw, kind: str, text: str, name: str, meta: dict[str, Any],
              box: tuple[int, int, int, int]) -> None:
    if kind in WAVE_KINDS:
        draw_wave(d, name, box)
    elif kind in MONO_KINDS:
        draw_mono(d, text, box)
    else:
        draw_prose(d, body_text(kind, text) or str(meta.get("note") or ""), box)
