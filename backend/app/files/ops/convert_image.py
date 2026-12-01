# backend/app/files/ops/convert_image.py
"""Image conversions with Pillow: png, jpg and pdf output; EXIF (GPS included) is never written."""

import io
import warnings

from PIL import Image, ImageOps

from app.files.ops.stored import OpsError

MAX_INPUT = 25 * 1024 * 1024
MAX_SIDE = 8000
EXIF_NOTE = "EXIF metadata (including GPS position) was removed from the output."


def _open(raw: bytes) -> Image.Image:
    if len(raw) > MAX_INPUT:
        raise OpsError(f"the image is larger than {MAX_INPUT // (1024 * 1024)} MB")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            im = Image.open(io.BytesIO(raw))
            if max(im.size) > MAX_SIDE:
                raise OpsError(f"the image is larger than {MAX_SIDE} px on a side")
            im.load()
    except OpsError:
        raise
    except Exception as e:  # Pillow raises many types on corrupt or bomb images
        raise OpsError(f"the image cannot be decoded ({type(e).__name__})") from e
    return ImageOps.exif_transpose(im)  # rotate by the EXIF orientation now: the tag itself is dropped


def _rgb(im: Image.Image) -> Image.Image:
    if im.mode in ("RGBA", "LA", "P"):
        rgba = im.convert("RGBA")
        base = Image.new("RGB", rgba.size, "white")
        base.paste(rgba, mask=rgba.getchannel("A"))
        return base
    return im.convert("RGB")


def convert(raw: bytes, to: str) -> bytes:
    im = _open(raw)
    out = io.BytesIO()
    if to == "png":
        im.convert("RGBA" if "A" in im.mode or im.mode == "P" else "RGB").save(out, "PNG")
    elif to == "jpg":
        _rgb(im).save(out, "JPEG", quality=90)
    else:
        _rgb(im).save(out, "PDF", resolution=150.0)
    return out.getvalue()
