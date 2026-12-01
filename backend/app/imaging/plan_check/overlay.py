# backend/app/imaging/plan_check/overlay.py
"""overlay: source plan, rendered plan and a 50 percent blend side by side in one JPEG (alignment is rough)."""

import io

from PIL import Image, ImageChops, ImageDraw

from app.imaging.plan_check.render import FOOTER, font

MAX_WIDTH = 1800
MAX_BYTES = 600_000
PANEL_HEIGHT = 800
ALIGNMENT_NOTE = (
    "ROUGH ALIGNMENT: the model is scaled onto the dark-ink extent of the source plan, which also holds margins, "
    "title block and dimension lines"
)
Box = tuple[int, int, int, int]


def ink_box(img: Image.Image, dark: int = 110, keep: float = 0.01) -> Box:
    """Box around the dark pixels, ignoring the sparsest `keep` share of rows and columns on each side (stray marks, frames)."""
    mask = img.convert("L").point([255 if v < dark else 0 for v in range(256)])
    cols = [mask.resize((mask.width, 1), Image.Resampling.BOX).getpixel((i, 0)) for i in range(mask.width)]
    rows = [mask.resize((1, mask.height), Image.Resampling.BOX).getpixel((0, i)) for i in range(mask.height)]

    def span(profile: list) -> tuple[int, int]:
        hits = [i for i, v in enumerate(profile) if v > 0]
        if not hits:
            return 0, len(profile)
        cut = int(len(hits) * keep)
        return hits[cut], hits[len(hits) - 1 - cut] + 1

    (x0, x1), (y0, y1) = span(cols), span(rows)
    return x0, y0, max(x1, x0 + 1), max(y1, y0 + 1)


def model_box(model: Image.Image) -> Box:
    """Box around the drawn plan, without the scale bar footer."""
    body = model.crop((0, 0, model.width, model.height - FOOTER))
    bbox = ImageChops.difference(body.convert("RGB"), Image.new("RGB", body.size, "white")).getbbox()
    return bbox or (0, 0, body.width, body.height)


def aligned_model(source: Image.Image, model: Image.Image) -> Image.Image:
    """The rendered plan on a white canvas of the source size, its walls fitted into the source ink box (aspect kept)."""
    sx0, sy0, sx1, sy1 = ink_box(source)
    mx0, my0, mx1, my1 = model_box(model)
    k = min((sx1 - sx0) / (mx1 - mx0), (sy1 - sy0) / (my1 - my0))
    piece = model.crop((mx0, my0, mx1, my1)).resize(
        (max(1, round((mx1 - mx0) * k)), max(1, round((my1 - my0) * k))), Image.Resampling.LANCZOS
    )
    canvas = Image.new("RGB", source.size, "white")
    canvas.paste(piece, (sx0 + ((sx1 - sx0) - piece.width) // 2, sy0 + ((sy1 - sy0) - piece.height) // 2))
    return canvas


def _panel(img: Image.Image, width: int, height: int, label: str) -> Image.Image:
    panel = Image.new("RGB", (width, height), "white")
    fit = img.copy()
    fit.thumbnail((width, height - 24), Image.Resampling.LANCZOS)
    panel.paste(fit, ((width - fit.width) // 2, 24))
    draw = ImageDraw.Draw(panel)
    draw.rectangle([0, 0, width - 1, 21], fill=(40, 40, 40))
    draw.text((6, 11), label, fill="white", font=font(14), anchor="lm")
    draw.rectangle([0, 0, width - 1, height - 1], outline=(150, 150, 150))
    return panel


def overlay(source_image_bytes: bytes, rendered_png: bytes) -> bytes:
    """JPEG (quality 80, at most 1800 px wide, under 600 kB) with the panels SOURCE, MODEL and OVERLAY."""
    source = Image.open(io.BytesIO(source_image_bytes)).convert("RGB")
    model = Image.open(io.BytesIO(rendered_png)).convert("RGB")
    fitted = aligned_model(source, model)
    blend = Image.blend(source, fitted, 0.5)
    width = (MAX_WIDTH - 4) // 3
    height = min(PANEL_HEIGHT, round(width * source.height / source.width) + 24)
    panels = [
        _panel(source, width, height, "SOURCE"),
        _panel(model, width, height, "MODEL"),
        _panel(blend, width, height, "OVERLAY (rough)"),
    ]
    sheet = Image.new("RGB", (MAX_WIDTH, height + 22), "white")
    for i, p in enumerate(panels):
        sheet.paste(p, (i * (width + 2), 0))
    ImageDraw.Draw(sheet).text((6, height + 11), ALIGNMENT_NOTE, fill=(120, 0, 0), font=font(12), anchor="lm")
    for quality in (80, 70, 60):
        out = io.BytesIO()
        sheet.save(out, format="JPEG", quality=quality)
        if out.tell() <= MAX_BYTES:
            break
    return out.getvalue()
