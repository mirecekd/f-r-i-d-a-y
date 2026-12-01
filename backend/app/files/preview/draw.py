# backend/app/files/preview/draw.py
"""Fonts, colours and text layout helpers of the preview renderer (Pillow only)."""

import unicodedata
from functools import lru_cache
from typing import Any

from PIL import ImageFont

INK = (40, 44, 52)
MUTED = (120, 126, 136)
BORDER = (170, 176, 186)
SHEET = (255, 255, 255)
BAR_COLOURS = {
    "pdf": (200, 70, 60), "docx": (50, 100, 190), "odt": (50, 100, 190), "xlsx": (40, 140, 80), "csv": (20, 140, 150),
    "epub": (215, 150, 30), "text": (110, 116, 126), "markdown": (110, 116, 126), "code": (110, 116, 126),
}
MAX_WORD = 60  # longer runs of characters are cut: bounds the work on minified or binary-like text
DEFAULT_BAR = (110, 116, 126)
_FONT_DIRS = ("", "/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/dejavu/", "/usr/share/fonts/TTF/")
_FILES = {"sans": "DejaVuSans.ttf", "bold": "DejaVuSans-Bold.ttf", "mono": "DejaVuSansMono.ttf"}


@lru_cache(maxsize=32)
def font(style: str, size: int) -> Any:
    """DejaVu when the system has it, otherwise Pillow's built-in font at that size."""
    for folder in _FONT_DIRS:
        try:
            return ImageFont.truetype(folder + _FILES.get(style, _FILES["sans"]), size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def ascii_fold(text: str) -> str:
    """Characters a font cannot draw become their ASCII base (or vanish); keeps layout deterministic."""
    return unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()


def fit(text: str, face: Any, width: int) -> str:
    """The text cut with '..' so it is at most `width` pixels wide."""
    if face.getlength(text) <= width:
        return text
    while text and face.getlength(text + "..") > width:
        text = text[:-1]
    return text + ".."


def wrap(text: str, face: Any, width: int) -> list[str]:
    """Greedy word wrap; very long words are broken."""
    lines: list[str] = []
    line = ""
    for word in (w[:MAX_WORD] for w in text.split()):
        trial = f"{line} {word}".strip()
        if face.getlength(trial) <= width:
            line = trial
            continue
        if line:
            lines.append(line)
        while face.getlength(word) > width and len(word) > 1:
            cut = len(word)
            while cut > 1 and face.getlength(word[:cut]) > width:
                cut -= 1
            lines.append(word[:cut])
            word = word[cut:]
        line = word
    if line:
        lines.append(line)
    return lines
