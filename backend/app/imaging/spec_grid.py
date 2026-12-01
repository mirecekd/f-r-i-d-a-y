# backend/app/imaging/spec_grid.py
"""Window grid on the front facade of a laid-out storey."""

from typing import Any


def grid_windows(storey_rooms: list[dict[str, Any]], cols: int) -> list[dict[str, Any]]:
    """Spread `cols` windows over the south facade rooms that have no south window of their own."""
    storey_rooms = [r for r in storey_rooms if not r.get("polygon")]
    if not storey_rooms:
        return []
    front = max(r["rect"][1] + r["rect"][3] for r in storey_rooms)
    row = [r for r in storey_rooms if abs(r["rect"][1] + r["rect"][3] - front) < 0.02 and not any(o["wall"] == "s" for o in r["windows"])]
    total = sum(r["rect"][2] for r in row) or 1.0
    out = []
    for r in row:
        n = max(1, round(cols * r["rect"][2] / total)) if cols > 1 else (1 if r is row[0] else 0)
        slot = r["rect"][2] / max(n, 1)
        for k in range(n):
            if slot >= 1.5:
                out.append({"id": f"{r['id']}-gw{k + 1}", "room": r["id"], "side": "s", "kind": "window",
                            "offset": round(k * slot + (slot - 1.2) / 2, 3), "width": 1.2})
    return out
