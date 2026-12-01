# backend/app/recordings_validate.py
"""Strict validation of an uploaded gesture recording: only whitelisted keys survive, everything else is dropped."""

import math
import re
from typing import Any

SCENARIO_RE = re.compile(r"^[A-Za-z0-9-]{1,24}$")
MAX_FRAMES = 1200
MAX_STEPS = 8
LANDMARKS = 21


class Invalid(ValueError):
    """The body is not a valid recording (reported as HTTP 400)."""


def _num(v: Any, limit: float | None = None) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise Invalid("expected a finite number")
    if limit is not None and abs(v) >= limit:
        raise Invalid("number out of range")
    return float(v)


def _text(v: Any, limit: int) -> str:
    if not isinstance(v, str) or len(v) > limit:
        raise Invalid(f"expected a string of at most {limit} characters")
    return v


def _landmark(p: Any) -> list[float]:
    if not isinstance(p, list) or len(p) != 3:
        raise Invalid("a landmark is [x, y, z]")
    return [_num(c, 10) for c in p]


def _hand(h: Any) -> dict[str, Any]:
    if not isinstance(h, dict):
        raise Invalid("a hand is an object")
    marks = h.get("landmarks")
    if not isinstance(marks, list) or len(marks) != LANDMARKS:
        raise Invalid(f"a hand has exactly {LANDMARKS} landmarks")
    return {"handedness": _text(h.get("handedness"), 12), "score": _num(h.get("score")), "landmarks": [_landmark(p) for p in marks]}


def _frame(f: Any) -> dict[str, Any]:
    if not isinstance(f, dict):
        raise Invalid("a frame is an object")
    hands = f.get("hands")
    if not isinstance(hands, list) or len(hands) > 2:
        raise Invalid("a frame has at most 2 hands")
    return {"t": _num(f.get("t")), "hands": [_hand(h) for h in hands]}


def _step(s: Any) -> dict[str, Any]:
    if not isinstance(s, dict):
        raise Invalid("a step is an object")
    return {"label": _text(s.get("label"), 120), "startMs": _num(s.get("startMs")), "endMs": _num(s.get("endMs"))}


def validate(body: Any) -> dict[str, Any]:
    """Returns {scenario, note, steps, frames} built only from validated values."""
    if not isinstance(body, dict):
        raise Invalid("the body must be an object")
    scenario = body.get("scenario")
    if not isinstance(scenario, str) or not SCENARIO_RE.match(scenario):
        raise Invalid("scenario must match [A-Za-z0-9-]{1,24}")
    rec = body.get("recording")
    if not isinstance(rec, dict) or rec.get("format") != "friday-gesture-recording" or rec.get("version") != 1:
        raise Invalid("recording must be a friday-gesture-recording v1 object")
    frames = rec.get("frames")
    if not isinstance(frames, list) or len(frames) > MAX_FRAMES:
        raise Invalid(f"frames must be a list of at most {MAX_FRAMES}")
    steps = body.get("steps", [])
    if not isinstance(steps, list) or len(steps) > MAX_STEPS:
        raise Invalid(f"steps must be a list of at most {MAX_STEPS}")
    note = body.get("note", "")
    return {"scenario": scenario, "note": _text(note, 400), "steps": [_step(s) for s in steps], "frames": [_frame(f) for f in frames]}
