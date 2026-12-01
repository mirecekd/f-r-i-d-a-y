# backend/app/imaging/plan_check/render.py
"""plan_png: a top-down floor plan of a generated building model, drawn with Pillow only (no browser, no WebGL)."""

import io
import math
import unicodedata
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.imaging.plan_check.shapes import PlanShapes, read_shapes
from app.model3d.model import Model
from app.model3d.packs.building.build import building_from_spec

MARGIN = 60
FOOTER = 70
MAX_HEIGHT = 1600
WALL = (35, 35, 35)
DOOR = (214, 40, 40)
WINDOW = (30, 90, 220)
FILLS = ((255, 244, 214), (221, 238, 255), (226, 245, 226), (255, 226, 232), (240, 230, 255), (255, 236, 214))
_FONTS = ("DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def ascii_fold(text: str) -> str:
    return unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()


def font(size: int) -> Any:
    for name in _FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def model_of(spec_or_model: Model | dict[str, Any]) -> Model:
    """A Model as is; a building spec is built into parts first."""
    if isinstance(spec_or_model, Model):
        return spec_or_model
    return Model.from_dict({"id": "plan", "units": "m", "parts": building_from_spec(spec_or_model)})


def plan_png(spec_or_model: Model | dict[str, Any], width: int = 1400, storey: str | None = None) -> bytes:
    """PNG of one storey (default: the lowest): rooms filled and named, walls dark, doors red, windows blue, scale bar and size."""
    shapes = read_shapes(model_of(spec_or_model), storey)
    x0, y0, x1, y1 = shapes.bounds()
    w_m, d_m = max(x1 - x0, 0.1), max(y1 - y0, 0.1)
    scale = min((width - 2 * MARGIN) / w_m, (MAX_HEIGHT - 2 * MARGIN - FOOTER) / d_m)
    height = int(d_m * scale + 2 * MARGIN + FOOTER)
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)

    def px(p: tuple[float, float]) -> tuple[float, float]:
        return MARGIN + (p[0] - x0) * scale, MARGIN + (p[1] - y0) * scale

    _draw_rooms(draw, shapes, px)
    _draw_walls(draw, shapes, px, scale)
    _draw_footer(draw, width, height, w_m, d_m, scale)
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


def _draw_rooms(draw: ImageDraw.ImageDraw, shapes: PlanShapes, px: Any) -> None:
    f = font(16)
    for i, r in enumerate(shapes.rooms):
        pts = [px(p) for p in r["polygon"]]
        draw.polygon(pts, fill=FILLS[i % len(FILLS)])
        cx = sum(p[0] for p in pts) / len(pts)
        cy = sum(p[1] for p in pts) / len(pts)
        draw.text((cx, cy), ascii_fold(r["name"])[:28], fill=(20, 20, 20), font=f, anchor="mm")


def _band(a: tuple[float, float], b: tuple[float, float], half: float) -> list[tuple[float, float]]:
    """Corners of the rectangle of half-width `half` around the segment a-b (pixels), the ends extended by `half`."""
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    ux, uy = math.cos(ang) * half, math.sin(ang) * half
    nx, ny = -uy, ux
    a2, b2 = (a[0] - ux, a[1] - uy), (b[0] + ux, b[1] + uy)
    return [(a2[0] + nx, a2[1] + ny), (b2[0] + nx, b2[1] + ny), (b2[0] - nx, b2[1] - ny), (a2[0] - nx, a2[1] - ny)]


def _draw_walls(draw: ImageDraw.ImageDraw, shapes: PlanShapes, px: Any, scale: float) -> None:
    for a, b, t in shapes.walls:
        draw.polygon(_band(px(a), px(b), max(t * scale / 2, 1.5)), fill=WALL)
    for a, b, kind in shapes.openings:
        draw.polygon(_band(px(a), px(b), max(0.12 * scale, 3.0)), fill=DOOR if kind == "door" else WINDOW)


def _draw_footer(draw: ImageDraw.ImageDraw, width: int, height: int, w_m: float, d_m: float, scale: float) -> None:
    f = font(18)
    y = height - FOOTER + 25
    bar_m = next((m for m in (0.5, 1, 2, 5, 10) if m * scale >= 80), 10)
    draw.line([(MARGIN, y), (MARGIN + bar_m * scale, y)], fill=WALL, width=4)
    draw.text((MARGIN + bar_m * scale + 12, y), f"{bar_m:g} m", fill=WALL, font=f, anchor="lm")
    draw.text((width - MARGIN, y), f"{w_m:.1f} x {d_m:.1f} m", fill=WALL, font=f, anchor="rm")
