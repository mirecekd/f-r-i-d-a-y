# backend/app/assets/web/sets_logic.py
"""Pure logic of part-set search: query variants, title matching, anatomical side, frame (collection) keys, picking one consistent set."""

import re
from dataclasses import dataclass, field

from app.assets.web.model import Hit

BODYPARTS = "bodyparts3d"
# Commons categories that hold per-part files of one subject; the first one is BodyParts3D (one shared millimetre frame).
CATEGORIES = ("STL files from BodyParts3D", "3D models of human anatomy")
ALIASES = {"carpal": ("calpal", "carpals"), "carpals": ("calpal",), "hand": ("hand bones",), "rib": ("ribs",)}  # titles on Commons contain typos
_SIDE = re.compile(r"\b(left|right)\b", re.I)
_SPLIT = re.compile(r"[^a-z0-9]+")
MAX_TERMS = 12
FRAME_NOISE = frozenset({"left", "right", "human", "the", "a", "3d", "model", "of"})  # not part of the upload-group prefix


def words(text: str) -> list[str]:
    return [w for w in _SPLIT.split(text.lower()) if w]


def stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def variants(term: str) -> list[str]:
    """Query forms for one English term: the term alone, `<term> bone`, `BodyParts3D <term>`; deduplicated, in order."""
    term = " ".join(term.split())[:80]
    out: list[str] = []
    for v in (term, f"{term} bone", f"BodyParts3D {term}"):
        if v and v.lower() not in {o.lower() for o in out}:
            out.append(v)
    return out


def side_of(title: str) -> str:
    """`left`, `right` or `none` as the title says it."""
    found = {m.lower() for m in _SIDE.findall(title)}
    return "left" if found == {"left"} else "right" if found == {"right"} else "none"


def title_words(hit: Hit) -> set[str]:
    return {stem(w) for w in words(hit.title.removeprefix("File:"))}


def match_score(term: str, hit: Hit) -> float:
    """0 when the title does not name the term; otherwise higher for tighter titles (`Radius` beats `Radius and ulna of a cat skeleton`)."""
    have = title_words(hit)
    forms = [term, *ALIASES.get(term.lower(), ())]
    for form in forms:
        want = {stem(w) for w in words(form)} - {"bone", "bones"}
        if want and want <= have:
            extra = len(have - want - {"bone", BODYPARTS, "stl"})
            return 1.0 / (1 + extra)
    return 0.0


def frame_of(title: str, author: str) -> str:
    """Parts with the same key very probably share a coordinate frame: BodyParts3D, or the same author and first title word."""
    title = title.removeprefix("File:").lower()
    if title.startswith(BODYPARTS):
        return BODYPARTS
    first = [w for w in words(title) if w not in FRAME_NOISE][:1]
    return f"{author.lower()}|{first[0] if first else ''}"


def frame_key(hit: Hit) -> str:
    return frame_of(hit.title, hit.author)


@dataclass
class TermPick:
    term: str
    hit: Hit | None = None
    side: str = "none"
    alternatives: list[str] = field(default_factory=list)


SIDES = ("right", "left", "any")


def _side_rank(side: str, wanted: str = "right") -> int:
    """0 is best. `right` (default) and `left` rank the other side last, so it is chosen only when nothing else names the term; `any` ranks nothing."""
    if wanted == "any":
        return 0
    return 0 if side == wanted else 1 if side == "none" else 2


def choose(terms: list[str], pools: dict[str, list[Hit]], collection: str | None = None, side: str = "right") -> tuple[list[TermPick], bool]:
    """One best hit per term, all from the frame key that covers most terms (or the one named by `collection`). Returns (picks, same_frame)."""
    scored = {t: [(match_score(t, h), h) for h in pools.get(t, [])] for t in terms}
    scored = {t: [(s, h) for s, h in v if s > 0] for t, v in scored.items()}
    marker = (collection or "").lower().strip()
    if marker:
        scored = {t: [(s, h) for s, h in v if marker in h.title.lower() or marker in frame_key(h)] or v for t, v in scored.items()}
    votes: dict[str, int] = {}
    for v in scored.values():
        for key in {frame_key(h) for _, h in v}:
            votes[key] = votes.get(key, 0) + 1
    ranked = sorted(votes, key=lambda k: (-votes[k], k != BODYPARTS, k))
    picks: list[TermPick] = []
    for t in terms:
        options = scored[t]
        dominant = next((k for k in ranked if any(frame_key(h) == k for _, h in options)), None)
        in_frame = [(s, h) for s, h in options if frame_key(h) == dominant] or options
        in_frame.sort(key=lambda sh: (_side_rank(side_of(sh[1].title), side), -sh[0], len(sh[1].title)))
        chosen = in_frame[0][1] if in_frame else None
        others = sorted(options, key=lambda sh: -sh[0])
        picks.append(TermPick(t, chosen, side_of(chosen.title) if chosen else "none", [h.title for _, h in others if h is not chosen][:3]))
    keys = {frame_key(p.hit) for p in picks if p.hit}
    return picks, len(keys) == 1


def overall_side(sides: list[str]) -> str:
    known = {s for s in sides if s != "none"}
    return known.pop() if len(known) == 1 else "mixed" if known else "none"
