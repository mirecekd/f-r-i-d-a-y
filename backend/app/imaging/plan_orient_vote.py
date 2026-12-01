# backend/app/imaging/plan_orient_vote.py
"""The vision side of the orientation check: four rotated thumbnails in one labelled grid, asked several times, majority wins."""

import io
from collections import Counter
from typing import Any

from PIL import Image, ImageDraw

from app.imaging.plan_orient_text import ROTATIONS, TRANSPOSE
from app.vision.parse import AnalysisParseError, extract_json

THUMB_PX = 700
VOTES = 3
CELLS = "ABCD"  # cell A is the image as it is, B turned 90 clockwise, C 180, D 270
PROMPT = """You get ONE image: a 2 x 2 grid of the SAME scanned floor plan turned four ways, cells labelled A (top left), B (top right),
C (bottom left), D (bottom right). Exactly one cell shows the plan upright: its text (room numbers, dimension figures, title block)
reads horizontally from left to right and the letters are not upside down.
Reply with ONE JSON object and nothing else: {"upright": "A" or "B" or "C" or "D", "confidence": 0..1}."""


def _confidence(v: Any) -> float:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= 1 else 0.0


def parse_cell(text: str) -> dict[str, Any]:
    raw = extract_json(text)
    cell = str(raw.get("upright", "")).strip().upper()
    conf = raw.get("confidence")
    if cell not in tuple(CELLS):
        raise AnalysisParseError('"upright" must be A, B, C or D')
    return {"degrees": ROTATIONS[CELLS.index(cell)], "confidence": _confidence(conf)}


def grid_jpeg(jpeg: bytes) -> bytes:
    """The four turns of the plan, each at most THUMB_PX per side, in a 2 x 2 grid with the cell letters drawn on."""
    with Image.open(io.BytesIO(jpeg)) as src:
        thumb = src.convert("RGB")
    thumb.thumbnail((THUMB_PX, THUMB_PX))
    side = max(thumb.size)
    grid = Image.new("RGB", (side * 2, side * 2), "white")
    draw = ImageDraw.Draw(grid)
    for n, degrees in enumerate(ROTATIONS):
        cell = thumb.transpose(TRANSPOSE[degrees]) if degrees else thumb
        x, y = (n % 2) * side, (n // 2) * side
        grid.paste(cell, (x, y))
        draw.rectangle([x, y, x + side - 1, y + side - 1], outline=(255, 0, 0), width=3)
        draw.rectangle([x + 4, y + 4, x + 54, y + 54], fill=(255, 0, 0))
        draw.text((x + 22, y + 22), CELLS[n], fill="white")
    out = io.BytesIO()
    grid.save(out, "JPEG", quality=85)
    return out.getvalue()


def majority(votes: list[dict[str, Any]]) -> int | None:
    """The most voted rotation (ties go to the higher summed confidence); None without a vote."""
    if not votes:
        return None
    count: Counter[int] = Counter()
    weight: Counter[int] = Counter()
    for v in votes:
        count[v["degrees"]] += 1
        weight[v["degrees"]] += v.get("confidence", 0.0)
    return max(count, key=lambda d: (count[d], weight[d]))
