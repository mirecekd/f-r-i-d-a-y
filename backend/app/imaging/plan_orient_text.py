# backend/app/imaging/plan_orient_text.py
"""Which way a plan is turned, from its own ink: printed text lines are horizontal when the plan is upright (Pillow only)."""

from PIL import Image

ROTATIONS = (0, 90, 180, 270)
TRANSPOSE = {90: Image.Transpose.ROTATE_270, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_90}
WORK_PX = 900  # the longer side the ink is measured at
INK_BELOW = 140  # grey values darker than this count as ink
CLIP_PERCENTILE = 0.9  # long wall lines are clipped to this percentile of the profile so that text lines still decide
AXIS_MARGIN = 1.15  # the horizontal-text score must beat the vertical one by this factor to be believed


def _profile_variance(ink: Image.Image) -> float:
    """Variance of the ink per row (fraction of ink pixels in the row), long lines clipped."""
    h = ink.size[1]
    rows = list(ink.resize((1, h), Image.Resampling.BOX).tobytes())
    cap = sorted(rows)[int(CLIP_PERCENTILE * (len(rows) - 1))]
    rows = [min(v, cap) if cap > 0 else v for v in rows]
    mean = sum(rows) / len(rows)
    return sum((v - mean) ** 2 for v in rows) / len(rows) / 255**2


def text_orientation_scores(image: Image.Image) -> dict[int, float]:
    """{degrees clockwise: score}: the variance of the row ink profile after turning the image by that angle. Text lines make
    the rows alternate between ink and gap, so the upright turn (or its 180 partner) scores highest. 0 and 180 (and 90 and 270)
    always score the same: this tells the AXIS, not the flip."""
    grey = image.convert("L")
    grey.thumbnail((WORK_PX, WORK_PX))
    ink = grey.point([255 if v < INK_BELOW else 0 for v in range(256)])
    horizontal, vertical = _profile_variance(ink), _profile_variance(ink.transpose(TRANSPOSE[90]))
    return {0: horizontal, 90: vertical, 180: horizontal, 270: vertical}


def local_axis(scores: dict[int, float]) -> int | None:
    """0 when the text lines run horizontally, 90 when vertically, None when the ink does not decide clearly."""
    if scores[0] > scores[90] * AXIS_MARGIN:
        return 0
    if scores[90] > scores[0] * AXIS_MARGIN:
        return 90
    return None


def decide(vision: int | None, axis: int | None) -> tuple[int, str]:
    """(degrees, how). The vision answer stands when it lies on the axis the ink found (or the ink found none); when the two
    disagree the ink decides the axis and the vision answer only decides the 180 flip. Without vision the ink axis is used."""
    if vision is None:
        return (axis or 0), ("local ink axis only" if axis is not None else "no answer")
    if axis is None or vision % 180 == axis:
        return vision, "vision" if axis is None else "vision and ink agree"
    return (axis + (180 if vision >= 180 else 0)) % 360, "ink axis, vision flip"
