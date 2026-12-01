# backend/app/model3d/packs/building/furnish_rules.py
"""Furnishing programmes as plain data: room type -> items with exact sizes (metres: width, depth, height) and placement rules.

place: wall (back to a wall) | run (consecutive along one wall) | beside (next to the anchor on its wall) | in_front (in front of
the anchor) | around (chair slots around the anchor) | centre (free floor near the room centre).
Other keys: alt_sizes (tried when the first size does not fit), front (clear depth kept in front, m), repeat, min_area (m2),
unless (only when that item was skipped), anchor, opposite_of, align (centre|start), gap, turn (degrees), pad, keep_path (default true)."""

import re
import unicodedata
from typing import Any

ROOM_WORDS: list[tuple[str, tuple[str, ...]]] = [
    ("stairs", ("stairs", "staircase", "schodiste")), ("garage", ("garage", "garaz")), ("pantry", ("pantry", "larder", "spiz")),
    ("living", ("living", "lounge", "obyvaci", "obyvak")), ("kitchen", ("kitchen", "kuchyn")),
    ("bathroom", ("bathroom", "koupelna")), ("wc", ("wc", "toilet", "zachod")), ("children", ("children", "kids", "detsk")),
    ("bedroom", ("bedroom", "loznice")), ("office", ("office", "study", "pracovna")),
    ("hallway", ("hallway", "hall", "corridor", "chodba", "zadveri", "vestibule")),
]
EXACT_WORDS = ("wc", "hall")  # short words must be a whole word, longer ones match as a prefix (Czech endings)

BASE = {"item": "base", "kind": "kitchen_unit", "size": [0.6, 0.6, 0.9], "color": "#d9d2c3", "place": "run"}
CHAIR = {"item": "chair", "kind": "chair", "size": [0.45, 0.45, 0.9], "color": "#d98f6f"}
BATH_PROGRAMME = [
    {"item": "bath", "kind": "generic", "size": [1.7, 0.75, 0.55], "alt_sizes": [[1.5, 0.7, 0.55]], "color": "#f2f4f6", "place": "wall"},
    {"item": "shower", "kind": "generic", "size": [0.9, 0.9, 2.0], "color": "#cfe6ee", "place": "wall", "unless": "bath"},
    {"item": "washbasin", "kind": "generic", "size": [0.6, 0.45, 0.85], "color": "#f2f4f6", "place": "wall", "front": 0.6},
    {"item": "toilet", "kind": "generic", "size": [0.4, 0.7, 0.78], "color": "#f2f4f6", "place": "wall", "front": 0.6, "avoid_door_facing": True},
    {"item": "washing_machine", "kind": "generic", "size": [0.6, 0.6, 0.85], "color": "#e4e7ea", "place": "wall", "min_area": 4.5},
]

PROGRAMMES: dict[str, list[dict[str, Any]]] = {
    "kitchen": [
        {"item": "fridge", "kind": "generic", "size": [0.6, 0.65, 1.8], "color": "#e4e7ea", "place": "run", "front": 0.6},
        BASE, {"item": "sink", "kind": "kitchen_unit", "size": [0.8, 0.6, 0.9], "color": "#c9d3d9", "place": "run", "front": 0.6},
        BASE, {"item": "hob", "kind": "kitchen_unit", "size": [0.6, 0.6, 0.9], "color": "#8c9096", "place": "run", "front": 0.6}, BASE,
        {"item": "dining_table", "kind": "table", "size": [1.4, 0.8, 0.75], "color": "#c99a62", "place": "centre", "min_area": 12, "pad": 0.6},
        {**CHAIR, "place": "around", "anchor": "dining_table", "repeat": 4}],
    "living": [
        {"item": "sofa", "kind": "sofa", "size": [2.0, 0.9, 0.85], "alt_sizes": [[1.5, 0.85, 0.85]], "color": "#7f9fd9", "place": "wall"},
        {"item": "cabinet", "kind": "generic", "size": [1.4, 0.45, 0.5], "alt_sizes": [[0.9, 0.4, 0.5]], "color": "#b88a5e", "place": "wall",
         "opposite_of": "sofa", "align": "centre"},
        {"item": "coffee_table", "kind": "table", "size": [1.0, 0.55, 0.4], "color": "#c99a62", "place": "in_front", "anchor": "sofa", "gap": 0.45}],
    "bedroom": [
        {"item": "bed", "kind": "bed", "size": [1.6, 2.0, 0.55], "alt_sizes": [[0.9, 2.0, 0.55]], "color": "#e0a96d", "place": "wall", "align": "centre"},
        {"item": "bedside_table", "kind": "generic", "size": [0.45, 0.4, 0.5], "color": "#b88a5e", "place": "beside", "anchor": "bed", "repeat": 2},
        {"item": "wardrobe", "kind": "wardrobe", "size": [1.0, 0.6, 2.0], "alt_sizes": [[0.8, 0.6, 2.0]], "color": "#b88a5e", "place": "wall", "front": 0.6}],
    "children": [
        {"item": "bed", "kind": "bed", "size": [0.9, 2.0, 0.55], "color": "#e0a96d", "place": "wall"},
        {"item": "desk", "kind": "desk", "size": [1.2, 0.6, 0.75], "color": "#c99a62", "place": "wall"},
        {**CHAIR, "place": "in_front", "anchor": "desk", "gap": 0.05, "turn": 180},
        {"item": "wardrobe", "kind": "wardrobe", "size": [0.8, 0.6, 2.0], "color": "#b88a5e", "place": "wall", "front": 0.6}],
    "office": [
        {"item": "desk", "kind": "desk", "size": [1.4, 0.7, 0.75], "color": "#c99a62", "place": "wall"},
        {**CHAIR, "place": "in_front", "anchor": "desk", "gap": 0.05, "turn": 180},
        {"item": "bookcase", "kind": "generic", "size": [0.8, 0.3, 1.8], "color": "#b88a5e", "place": "wall"}],
    "bathroom": BATH_PROGRAMME,
    "wc": [{"item": "toilet", "kind": "generic", "size": [0.4, 0.7, 0.78], "color": "#f2f4f6", "place": "wall", "front": 0.6, "avoid_door_facing": True},
           {"item": "washbasin", "kind": "generic", "size": [0.35, 0.3, 0.85], "color": "#f2f4f6", "place": "wall", "front": 0.4}],
    "hallway": [{"item": "coat_rack", "kind": "generic", "size": [0.9, 0.3, 1.8], "color": "#a07850", "place": "wall"},
                {"item": "shoe_shelf", "kind": "generic", "size": [0.8, 0.3, 0.9], "color": "#b88a5e", "place": "wall"}],
    "pantry": [{"item": "shelf", "kind": "generic", "size": [0.9, 0.4, 2.0], "alt_sizes": [[0.6, 0.4, 2.0]], "color": "#b88a5e", "place": "wall",
                "repeat": 3}],
    "garage": [], "stairs": [],
}
STYLE_BLEND = {"default": 0.0, "light": 0.35, "dark": -0.35}  # share moved towards white (positive) or black (negative)


def room_type(name: str, room_id: str = "") -> str | None:
    """Type of a room from its name, then its id; English and Czech words. None when nothing matches."""
    for text in (name, room_id):
        ascii_text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
        words = re.findall(r"[a-z0-9]+", ascii_text)
        for kind, keys in ROOM_WORDS:
            if any(w == k if k in EXACT_WORDS else w.startswith(k) for k in keys for w in words):
                return kind
    return None


def tint(color: str, style: str) -> str:
    """`#rrggbb` blended towards white or black for the style (default leaves it alone)."""
    share = STYLE_BLEND[style]
    target = 255 if share > 0 else 0
    chans = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(c + (target - c) * abs(share)):02x}" for c in chans)
