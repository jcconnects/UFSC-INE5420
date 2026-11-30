"""Phong illumination per pixel (trabalho 3.0).

Expected values come from the course formula I = Ia·ka + Il·[kd·(N·L) + ks·(R·V)^n],
R = 2(N·L)N - L, with Ia = Il = 1, worked out independently of this code for a
white object: ka = 0.1, kd = 0.5, ks = 0.2, n = 10.
"""

import numpy as np

from domain.lighting import Material, phong

MATERIAL = Material(ambient=0.1, diffuse=0.5, specular=0.2, shininess=10)
WHITE = (255, 255, 255)


def _shade(color, normal, to_light, to_viewer, **intensities):
    rows = [np.array([vector], dtype=float) for vector in (normal, to_light, to_viewer)]
    return tuple(int(channel) for channel in phong(color, *rows, MATERIAL, **intensities)[0])


def test_a_surface_facing_the_light_and_the_viewer_gets_all_three_terms():
    # I = 0.1 + 0.5 * 1 + 0.2 * 1^10 = 0.8 -> 204 of 255.
    assert _shade(WHITE, (0, 0, 1), (0, 0, 1), (0, 0, 1)) == (204, 204, 204)


def test_ambient_and_diffuse_take_the_object_colour_and_the_highlight_stays_white():
    # (0.1 + 0.5) * colour + 0.2 * 255.
    assert _shade((200, 100, 50), (0, 0, 1), (0, 0, 1), (0, 0, 1)) == (171, 111, 81)


def test_a_light_behind_the_surface_leaves_only_the_ambient_term():
    # N·L < 0: no diffuse, and no highlight either -- R would mirror light that
    # never reaches the surface.
    assert _shade((200, 100, 50), (0, 0, 1), (0, 0, -1), (0, 0, 1)) == (20, 10, 5)


def test_the_highlight_peaks_where_the_viewer_sees_the_mirrored_light():
    # Light at 45 degrees: seen along its mirror image R, I = 0.653553 (167);
    # seen along N, (R·V)^10 = 0.03125 and I = 0.459803 (117).
    at_mirror = _shade(WHITE, (0, 0, 1), (1, 0, 1), (-1, 0, 1))
    along_normal = _shade(WHITE, (0, 0, 1), (1, 0, 1), (0, 0, 1))
    assert at_mirror == (167, 167, 167)
    assert along_normal == (117, 117, 117)


def test_the_light_and_ambient_intensities_scale_their_terms():
    # Il = 0.5 halves the diffuse term and the highlight, Ia = 2 doubles the
    # ambient term: I = 2 * 0.1 + 0.5 * (0.5 + 0.2) = 0.55 -> 140 of 255.
    lit = _shade(WHITE, (0, 0, 1), (0, 0, 1), (0, 0, 1), light_intensity=0.5, ambient_intensity=2)
    assert lit == (140, 140, 140)
