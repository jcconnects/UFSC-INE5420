"""Blending joint orientations along the shortest arc, as quaternions.

A captured joint turns about three axes in turn (its BVH rotation channels).
The same orientation has two sets of such angles -- (a, b, c) and
(a + 180, 180 - b, c + 180) -- and captures do not always write a joint the
same way. Blended angle by angle, two poses written differently swing a limb
the long way round. As quaternions they blend along the shortest arc (slerp),
and the result is written back as angles about the same axes.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from .skeleton import Vec3

Quaternion = tuple[float, float, float, float]  # (w, x, y, z)
EVEN_ORDERS = {(0, 1, 2), (1, 2, 0), (2, 0, 1)}  # X-Y-Z and its rotations


def blend_angles(a: Sequence[float], b: Sequence[float], axes: Sequence[Vec3], weight: float) -> tuple[float, float, float]:
    """Blend two orientations given as angles (degrees) about three different axes (X, Y or Z) in turn."""
    return _to_angles(_slerp(_from_angles(a, axes), _from_angles(b, axes), weight), axes)


def _from_angles(angles: Sequence[float], axes: Sequence[Vec3]) -> Quaternion:
    """The turn about each axis in turn, each one in the frame the turns before it left behind."""
    q: Quaternion = (1.0, 0.0, 0.0, 0.0)
    for angle, (x, y, z) in zip(angles, axes):
        half = math.radians(angle) / 2.0
        s = math.sin(half)
        q = _multiply(q, (math.cos(half), x * s, y * s, z * s))
    return q


def _multiply(p: Quaternion, q: Quaternion) -> Quaternion:
    pw, px, py, pz = p
    qw, qx, qy, qz = q
    return (
        pw * qw - px * qx - py * qy - pz * qz,
        pw * qx + px * qw + py * qz - pz * qy,
        pw * qy - px * qz + py * qw + pz * qx,
        pw * qz + px * qy - py * qx + pz * qw,
    )


def _slerp(a: Quaternion, b: Quaternion, t: float) -> Quaternion:
    dot = sum(p * q for p, q in zip(a, b))
    if dot < 0.0:  # -b is the same orientation, on the near side of a
        b, dot = (-b[0], -b[1], -b[2], -b[3]), -dot
    if dot > 0.9995:  # nearly the same: a straight blend is as good, and sin(theta) would be ~0
        wa, wb = 1.0 - t, t
    else:
        theta = math.acos(dot)
        wa, wb = math.sin((1.0 - t) * theta) / math.sin(theta), math.sin(t * theta) / math.sin(theta)
    w, x, y, z = (wa * p + wb * q for p, q in zip(a, b))
    norm = math.sqrt(w * w + x * x + y * y + z * z)
    return w / norm, x / norm, y / norm, z / norm


def _to_angles(q: Quaternion, axes: Sequence[Vec3]) -> tuple[float, float, float]:
    """Angles (degrees) about three different axes in turn that make the orientation (Tait-Bryan)."""
    w, x, y, z = q
    m = (
        (1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)),
        (2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)),
        (2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)),
    )
    i, j, k = (axis.index(1.0) for axis in axes)
    sign = 1.0 if (i, j, k) in EVEN_ORDERS else -1.0
    middle = math.asin(max(-1.0, min(1.0, sign * m[i][k])))
    first = math.atan2(-sign * m[j][k], m[k][k])
    last = math.atan2(-sign * m[i][j], m[i][i])
    return math.degrees(first), math.degrees(middle), math.degrees(last)
