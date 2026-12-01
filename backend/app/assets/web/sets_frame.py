# backend/app/assets/web/sets_frame.py
"""One shared scale and origin for a set of meshes: the union bounding box in source units decides both."""

from collections.abc import Sequence

from app.assets.web.meshbox import MeshBox
from app.webpages.urlguard import UrlRefused


def union_box(boxes: Sequence[MeshBox]) -> MeshBox:
    if not boxes:
        raise UrlRefused("no parts to place")
    lo = (min(b.lo[0] for b in boxes), min(b.lo[1] for b in boxes), min(b.lo[2] for b in boxes))
    hi = (max(b.hi[0] for b in boxes), max(b.hi[1] for b in boxes), max(b.hi[2] for b in boxes))
    return MeshBox(lo, hi, sum(b.triangles for b in boxes))


def shared_frame(boxes: Sequence[MeshBox], fit_total: float) -> tuple[float, tuple[float, float, float]]:
    """(unit, origin): scene units per source unit so the largest dimension of the union equals `fit_total`, and the union's centre."""
    union = union_box(boxes)
    largest = max(union.size)
    if not largest > 1e-9:
        raise UrlRefused("the parts have no size")
    origin = ((union.lo[0] + union.hi[0]) / 2, (union.lo[1] + union.hi[1]) / 2, (union.lo[2] + union.hi[2]) / 2)
    return fit_total / largest, origin
