# backend/app/files/preview/table.py
"""Draw a real grid (header shaded) for CSV and XLSX previews."""

import csv
import io
from typing import Any

from PIL import ImageDraw

from app.files.preview.draw import BORDER, INK, ascii_fold, fit, font

MAX_ROWS, MAX_COLS = 6, 5
HEADER_FILL = (214, 232, 222)


def grid_of(meta: dict[str, Any], text: str) -> list[list[str]]:
    """Header plus rows of the first stored table; without tables the text is parsed as delimited lines."""
    tables = meta.get("tables") or []
    if tables:
        first = tables[0]
        return [list(map(str, first.get("columns") or []))] + [list(map(str, r)) for r in first.get("rows") or []]
    delimiter = str((meta.get("meta") or {}).get("delimiter") or ",")
    lines = [ln for ln in text.split("\n") if ln.strip()][:MAX_ROWS]
    return [row for row in csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter[:1] or ",")]


def draw_grid(d: ImageDraw.ImageDraw, grid: list[list[str]], box: tuple[int, int, int, int]) -> None:
    x, y, w, _h = box
    rows = [r[:MAX_COLS] for r in grid[:MAX_ROWS] if r]
    cols = max((len(r) for r in rows), default=0)
    if not cols:
        return
    cw, rh, face = w // cols, 15, font("sans", 8)
    for ri, row in enumerate(rows):
        top = y + ri * rh
        if ri == 0:
            d.rectangle((x, top, x + cw * cols, top + rh), fill=HEADER_FILL)
        for ci in range(cols):
            left = x + ci * cw
            d.rectangle((left, top, left + cw, top + rh), outline=BORDER)
            cell = ascii_fold(row[ci]) if ci < len(row) else ""
            d.text((left + 3, top + 3), fit(cell, face, cw - 6), font=font("bold", 8) if ri == 0 else face, fill=INK)
