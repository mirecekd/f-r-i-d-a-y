# backend/tests/test_plan_geometry_probe.py
"""geometry_probe: per-room image box, metre box and plan position from a saved analysis; the debug sidecar only with FRIDAY_PLAN_DEBUG=1."""

from app.imaging.plan_check import geometry_probe as gp
from tests.imaging_helpers import analysis, room

DIMS = [{"value_mm": 6000, "p1": [0, 700], "p2": [600, 700]}]  # 0.01 m per unit on a 1000 x 500 image


def planned():
    a = analysis(
        [
            room(
                "Garage",
                number="109",
                polygon=[[0, 300], [200, 300], [200, 500], [0, 500]],
                width_m=2.0,
                depth_m=1.0,
                dimension_source="label",
                dimension_confidence=1.0,
            ),
            room("Hall", number="100", polygon=[[0, 0], [200, 0], [200, 100], [0, 100]], dimension_source="estimate"),
        ]
    )
    a.update({"image_size": (1000, 500), "printed_dims": DIMS})
    return a


def test_probe_gives_image_metre_and_plan_positions():
    rep = gp.probe(planned())
    garage, hall = rep["rooms"]
    assert rep["scale_lines_count"] == 1 and abs(rep["scale_lines_m_per_px"] - 0.01) < 1e-9  # 6 m over 600 px
    assert garage["image_box"] == [0, 300, 200, 500] and garage["metre_box"] == [0.0, 1.5, 2.0, 2.5]
    assert garage["plan_xy_up"][1] < hall["plan_xy_up"][1]  # bottom of the page = smaller y when y is up
    assert rep["scale_labels_count"] == 1


def test_sidecar_is_written_only_when_asked(tmp_path, monkeypatch):
    monkeypatch.setenv("FRIDAY_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("FRIDAY_PLAN_DEBUG", raising=False)
    assert gp.write_debug_sidecar("house", planned()) is None
    monkeypatch.setenv("FRIDAY_PLAN_DEBUG", "1")
    path = gp.write_debug_sidecar("house", planned())
    assert path is not None and path.name == "house.plan.json" and path.parent == tmp_path / "models"
