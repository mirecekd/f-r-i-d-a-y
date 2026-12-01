# backend/app/imaging/plan_check/frames.py
"""Coordinate frames of a floor plan read from an image, and the one function that moves points between them."""

Pt = tuple[float, float]


def image_to_plan(
    points: list[Pt], rotation: int, size_px: tuple[int, int], scale: float | tuple[float, float], flip_y: bool = True
) -> list[Pt]:
    """Pixel points on a plan canvas -> plan metres.

    Frames:
      canvas  `points` and `size_px` = (width, height) are pixels of the canvas, x right, y DOWN, origin top-left. The canvas is the
              upright plan turned `rotation` degrees CLOCKWISE (0, 90, 180 or 270); rotation 0 is the upright image itself.
      upright the canvas turned back; x right (east), y down, origin top-left; text reads from left to right.
      plan    metres: x east, origin at the left edge of the upright image; y is NORTH (up the page, origin at its bottom edge)
              when `flip_y` is true, or SOUTH (down the page, origin at its top edge, the building pack frame) when false.
    `scale` is metres per pixel, one number or (x, y) per upright axis; both axes of the UPRIGHT image, never of the turned canvas.
    """
    if rotation not in (0, 90, 180, 270):
        raise ValueError(f"rotation must be 0, 90, 180 or 270, got {rotation}")
    w, h = size_px
    sx, sy = (scale, scale) if isinstance(scale, (int, float)) else scale
    upright_h = w if rotation in (90, 270) else h
    out: list[Pt] = []
    for x, y in points:
        if rotation == 0:
            u, v = x, y
        elif rotation == 90:  # upright (u, v) -> canvas (H - v, u)
            u, v = y, w - x
        elif rotation == 180:
            u, v = w - x, h - y
        else:  # 270: upright (u, v) -> canvas (v, W - u)
            u, v = h - y, x
        out.append((u * sx, (upright_h - v) * sy if flip_y else v * sy))
    return out
