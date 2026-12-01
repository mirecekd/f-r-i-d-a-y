# backend/tests/test_plan_frames.py
"""image_to_plan: the same shape gives the same plan metres whatever the canvas rotation, on non-square canvases, in both y frames."""

import pytest

from app.imaging.plan_check.frames import image_to_plan

UP_W, UP_H = 300, 200  # the upright plan image in pixels (not square)
L_SHAPE = [
    (20.0, 20.0),
    (200.0, 20.0),
    (200.0, 90.0),
    (90.0, 90.0),
    (90.0, 180.0),
    (20.0, 180.0),
]  # asymmetric: its mirror differs
GARAGE = [(10.0, 120.0), (80.0, 120.0), (80.0, 190.0), (10.0, 190.0)]  # bottom left of the upright image


def turn(points, degrees):
    """Points of the upright image on a canvas turned `degrees` clockwise, plus the canvas size (a forward model, not the inverse)."""
    w, h = UP_W, UP_H
    for _ in range(degrees // 90):  # one clockwise quarter turn: (x, y) -> (h - y, x) and the size swaps
        points = [(h - y, x) for x, y in points]
        w, h = h, w
    return points, (w, h)


def close(a, b):
    return len(a) == len(b) and all(
        abs(p[0] - q[0]) < 1e-9 and abs(p[1] - q[1]) < 1e-9 for p, q in zip(a, b, strict=True)
    )


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("flip_y", [True, False])
def test_the_same_shape_lands_in_the_same_place_whatever_the_rotation(rotation, flip_y):
    scale = (0.03, 0.02)  # metres per pixel on the x and y of the UPRIGHT image
    expected = image_to_plan(L_SHAPE, 0, (UP_W, UP_H), scale, flip_y)
    canvas, size = turn(L_SHAPE, rotation)
    assert close(image_to_plan(canvas, rotation, size, scale, flip_y), expected)


def test_y_is_up_when_flipped_and_down_when_not():
    ((x0, y0),) = image_to_plan([(0.0, 0.0)], 0, (UP_W, UP_H), 0.01)
    assert (x0, y0) == (0.0, 2.0)  # the top-left pixel is the northernmost point
    assert image_to_plan([(0.0, 0.0)], 0, (UP_W, UP_H), 0.01, flip_y=False) == [(0.0, 0.0)]


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_garage_bottom_left_has_the_smallest_x_and_y_in_plan_metres(rotation):
    canvas, size = turn(GARAGE + [(150.0, 20.0)], rotation)  # the last point is a room at the top of the page
    got = image_to_plan(canvas, rotation, size, 0.02)
    garage, other = got[:4], got[4]
    assert min(p[0] for p in garage) < other[0] and max(p[1] for p in garage) < other[1]
    assert min(p[1] for p in garage) == pytest.approx(0.2) and min(p[0] for p in garage) == pytest.approx(0.2)


def test_the_mirror_image_of_the_l_shape_is_detectable():
    plan = image_to_plan(L_SHAPE, 0, (UP_W, UP_H), 0.01)
    mirrored = image_to_plan([(UP_W - x, y) for x, y in L_SHAPE], 0, (UP_W, UP_H), 0.01)
    assert not close(plan, mirrored)
    assert min(p[0] for p in plan if p[1] == min(q[1] for q in plan)) == pytest.approx(
        0.2
    )  # the long arm is at the west on the top row


def test_a_rotation_other_than_a_quarter_turn_is_refused():
    with pytest.raises(ValueError):
        image_to_plan([(0.0, 0.0)], 45, (10, 10), 1.0)
