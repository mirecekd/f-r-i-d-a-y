# backend/app/imaging/spec_printed_scale.py
"""Scale a laid-out spec to the outer dimensions printed on the plan when the layout disagrees with them by more than 8 percent."""

from typing import Any

TOLERANCE = 0.08
RANGE = (0.4, 2.5)


def scale_to_printed(
    spec: dict[str, Any], printed: tuple[float, float] | None, notes: dict[str, list[str]]
) -> float | None:
    """Uniform factor applied to every room and opening offset (opening sizes stay real), or None when nothing changed.

    The printed width and depth are matched to the extent of the ground storey; the plan may swap the two, so the pairing
    with the smaller total deviation is used. A factor outside 0.4..2.5 is treated as a misread and ignored (asked about instead)."""
    if not printed:
        return None
    rects = [r["rect"] for r in spec["storeys"][0]["rooms"]]
    w = max(r[0] + r[2] for r in rects) - min(r[0] for r in rects)
    d = max(r[1] + r[3] for r in rects) - min(r[1] for r in rects)
    pairs = [(printed[0] / w, printed[1] / d), (printed[1] / w, printed[0] / d)]
    ratios = min(pairs, key=lambda p: abs(p[0] - 1) + abs(p[1] - 1))
    k = sum(ratios) / 2
    if max(abs(r - 1) for r in ratios) <= TOLERANCE:
        return None
    if not RANGE[0] <= k <= RANGE[1]:
        notes["questions"].append(
            f"The printed outer size {printed[0]:g} x {printed[1]:g} m does not match the layout ({w:.1f} x {d:.1f} m); what is the real size?"
        )
        return None
    for st in spec["storeys"]:
        for r in st["rooms"]:
            r["rect"] = [round(v * k, 3) for v in r["rect"]]
        for o in st["openings"]:
            o["offset"] = round(o["offset"] * k, 3)
    notes["conflicts"].append(
        f"Layout {w:.1f} x {d:.1f} m scaled by {k:.2f} to the printed outer size {printed[0]:g} x {printed[1]:g} m."
    )
    return k
