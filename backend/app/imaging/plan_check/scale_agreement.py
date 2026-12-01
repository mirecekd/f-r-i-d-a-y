# backend/app/imaging/plan_check/scale_agreement.py
"""Scale by agreement: every printed dimension line and every printed room size gives a metres-per-pixel ratio; the ratios are
clustered (1D, TOLERANCE) and the largest cluster decides. A lone or contradicted reading is flagged, never silently trusted."""

import statistics
from typing import NamedTuple

TOLERANCE = 0.08  # two ratios belong together when they differ by at most this fraction
MIN_AGREEING = 2  # fewer agreeing candidates than this: scale_confidence is low
MIN_FRACTION = 0.5  # a winning cluster holding less than this share of all candidates: scale_confidence is low


class Candidate(NamedTuple):
    kind: str  # "line" (printed dimension line) or "label" (room size printed inside a room)
    name: str
    ratio: float  # metres per pixel
    weight: float  # length of a dimension line in pixels (breaks ties), 0 for a label


class Agreement(NamedTuple):
    scale: float  # median ratio of the winning cluster
    members: list[Candidate]
    outliers: list[Candidate]
    fraction: float  # share of all candidates inside the winning cluster (the scale_agreement)
    low: bool


def agree(candidates: list[Candidate]) -> Agreement | None:
    """The winning cluster: the most members, then two or more printed room sizes (they are read more reliably than the end points
    of a long line), then the longest dimension lines. None without candidates."""
    if not candidates:
        return None
    best: list[Candidate] = []
    best_key: tuple[int, int, float] = (0, 0, 0.0)
    for anchor in candidates:
        group = [c for c in candidates if abs(c.ratio / anchor.ratio - 1) <= TOLERANCE]
        labelled = sum(c.kind == "label" for c in group)
        key = (len(group), labelled if labelled >= MIN_AGREEING else 0, sum(c.weight for c in group))
        if key > best_key:
            best, best_key = group, key
    fraction = len(best) / len(candidates)
    return Agreement(
        statistics.median(c.ratio for c in best),
        best,
        [c for c in candidates if c not in best],
        fraction,
        len(best) < MIN_AGREEING or fraction < MIN_FRACTION,
    )
