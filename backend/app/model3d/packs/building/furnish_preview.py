# backend/app/model3d/packs/building/furnish_preview.py
"""2D plan preview of a furnished building storey (Pillow only): rooms, walls, openings and furniture boxes with labels."""

from typing import Any

from PIL import Image, ImageDraw, ImageFont

from app.model3d.packs.building.furnish_ctx import door_zone, room_contexts
from app.model3d.packs.building.furnish_geom import Point, box
from app.model3d.packs.building.furniture import default_color, default_size
from app.model3d.packs.building.geom import bbox
from app.model3d.packs.building.spec import normalize

MARGIN = 30
FONT_FILES = ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf")  # the built-in font lacks accented letters


def load_font(size: int = 11) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for name in FONT_FILES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def room_centre(room: dict[str, Any] | None) -> Point | None:
    """Bounding-box centre of a room, where the pack puts an item that has no position."""
    if room is None:
        return None
    x0, y0, x1, y1 = bbox(room["polygon"])
    return [(x0 + x1) / 2, (y0 + y1) / 2]


def render_storey(storey: dict[str, Any], px_per_m: float = 60.0) -> Image.Image:
    """The storey as an RGB image: floors, room names, walls, door swings, windows and every furniture item with its name."""
    rooms = room_contexts(storey)
    pts = [p for r in rooms for p in r.poly]
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    w, h = max(p[0] for p in pts) - x0, max(p[1] for p in pts) - y0
    img = Image.new("RGB", (int(w * px_per_m) + 2 * MARGIN, int(h * px_per_m) + 2 * MARGIN), "white")
    draw, font = ImageDraw.Draw(img), load_font()

    def px(p: Point) -> tuple[float, float]:
        return MARGIN + (p[0] - x0) * px_per_m, MARGIN + (p[1] - y0) * px_per_m

    by_id = {r["id"]: r for r in storey["rooms"]}
    for r in rooms:
        draw.polygon([px(p) for p in r.poly], fill=by_id[r.id]["floor_color"])
    for r in rooms:
        for o in r.doors():
            draw.polygon([px(p) for p in door_zone(o)], outline="#9aa4b0")
    for r in rooms:
        draw.polygon([px(p) for p in r.poly], outline="#333333", width=3)
        for o in r.openings:
            a = [o.centre[0] - o.u[0] * o.width / 2, o.centre[1] - o.u[1] * o.width / 2]
            b = [o.centre[0] + o.u[0] * o.width / 2, o.centre[1] + o.u[1] * o.width / 2]
            draw.line([px(a), px(b)], fill="#e8e8e8" if o.kind == "door" else "#4aa3e0", width=5)
    for f in storey["furniture"]:
        pos = f.get("pos") or room_centre(by_id.get(f.get("room")))
        if pos is None:
            continue
        size = f.get("size") or default_size(f["kind"])
        quad = box(pos, size[0], size[1], f.get("rot", 0.0))
        draw.polygon([px(p) for p in quad], fill=f.get("color") or default_color(f["kind"]), outline="#222222")
        draw.line([px(quad[2]), px(quad[3])], fill="#222222", width=3)  # the front side
        draw.text(px(pos), str(f.get("name") or f["kind"]), fill="#111111", font=font, anchor="mm")
    for r in rooms:
        draw.text(px([r.centroid[0], min(p[1] for p in r.poly) + 0.15]), r.name, fill="#555555", font=font, anchor="mt")
    return img


def render_spec(spec: dict[str, Any], storey_index: int = 0, px_per_m: float = 60.0) -> Image.Image:
    return render_storey(normalize(spec)["storeys"][storey_index], px_per_m)
