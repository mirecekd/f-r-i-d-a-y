# backend/app/assets/web/set_anchors.py
"""Boxes and anchor points of the parts of a set in SOURCE units, so extras can be put between the ends of real parts."""

from collections.abc import Sequence
from typing import Any

from app.assets.web.meshbox import MeshBox

AXES = "xyz"


def _r(v: float) -> float:
    return round(v, 2)


def box_json(box: MeshBox) -> dict[str, Any]:
    return {"lo": [_r(v) for v in box.lo], "hi": [_r(v) for v in box.hi], "triangles": box.triangles}


def anchors_of(box: MeshBox) -> dict[str, Any]:
    """The two bbox end points along the longest axis (`end_a` at the low end, `end_b` at the high end, on the box centre line)."""
    size = box.size
    i = max(range(3), key=lambda k: size[k])
    centre = [(box.lo[k] + box.hi[k]) / 2 for k in range(3)]
    a, b = list(centre), list(centre)
    a[i], b[i] = box.lo[i], box.hi[i]
    return {"axis": AXES[i], "length": _r(size[i]), "end_a": [_r(v) for v in a], "end_b": [_r(v) for v in b]}


def gaps_of(missing: Sequence[str], found: Sequence[str]) -> dict[str, Any]:
    """The `gaps` hint: terms found in no shared frame, and how to bridge them with `extras` between anchors of the parts that exist."""
    if not missing:
        return {}
    first, last = (found[0], found[-1]) if found else ("<part>", "<part>")
    text = (
        f"no scan of {', '.join(missing)} exists in the frame of the other parts: build these with extras between anchors: "
        f"{first}.end_b and {last}.end_a (or any other pair of anchors from web_model_place_set with dry_run), "
        "tell the user they are approximations and offer a better scan if they need accuracy"
    )
    return {"missing": list(missing), "text": text}


def mirror_hint(wanted: str, picks: Sequence[tuple[str, str]]) -> dict[str, Any]:
    """When parts exist only on the other side than `wanted` (right or left), offer `mirror: 'x'` of web_model_place_set."""
    if wanted not in ("right", "left"):
        return {}
    other = [term for term, side in picks if side not in (wanted, "none")]
    if not other:
        return {}
    return {
        "wanted_side": wanted,
        "other_side_only": other,
        "text": f"only the {'left' if wanted == 'right' else 'right'}-side scan exists for {', '.join(other)}; place the set with mirror 'x' "
        f"to get a mirrored {wanted}-side copy and say that it is a mirror image",
    }
