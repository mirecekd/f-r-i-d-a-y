# backend/app/imaging/plan_check/geometry_probe.py
"""Dev helper: for every room the vision analysis returned, print its image box, metre box and plan position, plus the scales
the printed dimension lines and the printed room sizes imply, so a wrong scale, axis or rotation shows up as numbers.

    python -m app.imaging.plan_check.geometry_probe analysis.json     (the file written when FRIDAY_PLAN_DEBUG=1)
"""

import json
import os
import statistics
import sys
from pathlib import Path
from typing import Any

from app.imaging.plan_check.frames import image_to_plan
from app.imaging.plan_check.label_scales import label_scales
from app.imaging.plan_polygons import UNITS
from app.imaging.spec_scale import scale_from_dims
from app.model3d.store import models_dir, norm_id


def debug_enabled() -> bool:
    return os.getenv("FRIDAY_PLAN_DEBUG") == "1"


def write_debug_sidecar(model_id: str, analysis: dict[str, Any]) -> Path | None:
    """data/models/<id>.plan.json with the raw analysis when FRIDAY_PLAN_DEBUG=1 (never committed: data/ is ignored)."""
    if not debug_enabled():
        return None
    path = models_dir() / f"{norm_id(model_id)}.plan.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(analysis, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def probe(analysis: dict[str, Any]) -> dict[str, Any]:
    """{rotation, size_px, scale_lines, scale_labels, rooms: [{number, name, image_box, metre_box, plan_xy_up}]}.

    image_box is 0..1000 per axis of the upright image (x right, y down); metre_box is [x0, y0, x1, y1] metres with y down the page
    from the image corner; plan_xy_up is the centre in plan metres with y up (north)."""
    size = tuple(analysis.get("image_size") or (1000, 1000))
    size = (int(size[0]), int(size[1]))
    found = scale_from_dims(analysis.get("printed_dims") or [], size)
    rooms = analysis["storeys"][0]["rooms"]
    labels = label_scales(rooms, size)
    by_labels = statistics.median(s for _, s in labels) if labels else None
    scale = found[0] if found else by_labels
    out = []
    for r in rooms:
        poly = r.get("polygon")
        if not poly or not scale:
            continue
        px = [(p[0] * size[0] / UNITS, p[1] * size[1] / UNITS) for p in poly]
        down = image_to_plan(px, 0, size, scale, flip_y=False)
        up = image_to_plan(px, 0, size, scale)
        out.append(
            {
                "number": r.get("number"),
                "name": r["name"],
                "image_box": [
                    min(p[0] for p in poly),
                    min(p[1] for p in poly),
                    max(p[0] for p in poly),
                    max(p[1] for p in poly),
                ],
                "metre_box": [
                    round(v, 2)
                    for v in (
                        min(p[0] for p in down),
                        min(p[1] for p in down),
                        max(p[0] for p in down),
                        max(p[1] for p in down),
                    )
                ],
                "plan_xy_up": [round(sum(p[0] for p in up) / len(up), 2), round(sum(p[1] for p in up) / len(up), 2)],
            }
        )
    return {
        "rotation": analysis.get("rotations"),
        "size_px": size,
        "scale_lines_m_per_px": found[0] if found else None,
        "scale_lines_count": found[1] if found else 0,
        "scale_labels_m_per_px": by_labels,
        "scale_labels_count": len(labels),
        "rooms": out,
    }


def main(argv: list[str]) -> int:
    data = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    report = probe(data.get("analysis", data))
    for k, v in report.items():
        if k != "rooms":
            print(f"{k}: {v}")
    for r in report["rooms"]:
        print(
            f"{r['number'] or '-':>4} {r['name'][:22]:22} image {r['image_box']}  metres {r['metre_box']}  plan(up) centre {r['plan_xy_up']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
