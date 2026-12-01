# backend/app/assets/web/set_geom.py
"""Geometry of set extras: source frame (z up, millimetres) to scene frame (y up) and the Euler rotation that aims the local y axis along a vector."""

import math

Vec = tuple[float, float, float]


def to_scene(v: Vec, up: str = "z") -> Vec:
    """Source axes to scene axes: for z-up files the same turn as the mesh kind's `up: z` (rotation -90 degrees about x), (x, y, z) -> (x, z, -y); y-up is unchanged."""
    return (v[0], v[2], -v[1]) if up == "z" else v


def sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def length(v: Vec) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def euler_xyz_y_to(direction: Vec) -> Vec:
    """Euler angles (radians, three.js order XYZ, the scene `rot`) that turn the local +y axis onto `direction` by the shortest rotation."""
    n = length(direction)
    if not n > 0:
        return (0.0, 0.0, 0.0)
    x, y, z = direction[0] / n, direction[1] / n, direction[2] / n
    if y < -1 + 1e-12:  # opposite to +y: half a turn about x
        return (math.pi, 0.0, 0.0)
    # rotation axis = (0,1,0) x d = (z, 0, -x); angle from cos = y; Rodrigues matrix
    ax, az = z, -x
    s = math.sqrt(ax * ax + az * az)
    if s < 1e-12:
        return (0.0, 0.0, 0.0)
    ux, uz = ax / s, az / s
    c, sn = y, s
    t = 1 - c
    m11, m12, m13 = c + ux * ux * t, -uz * sn, ux * uz * t
    m22, m23 = c, -ux * sn
    m32, m33 = ux * sn, c + uz * uz * t
    ry = math.asin(max(-1.0, min(1.0, m13)))
    if abs(m13) < 0.9999999:
        return (math.atan2(-m23, m33), ry, math.atan2(-m12, m11))
    return (math.atan2(m32, m22), ry, 0.0)
