"""Phong illumination, evaluated per pixel (trabalho 3.0).

The course's local illumination model, for one point light:

    I = Ia·ka + Il·[ kd·(N·L) + ks·(R·V)^n ]        R = 2(N·L)N - L

N is the surface normal, L the direction to the light, V the direction to the
viewer and R the light's mirror image about N, all unit vectors. Ia is the
ambient light's intensity and Il the point light's; the light is white and
not attenuated with distance (the course's fatt = 1). The ambient and diffuse
terms take the object's colour; the specular highlight is the white of the
light. A light behind the surface (N·L <= 0) leaves the ambient term only.

Phong *shading* is this model computed at every pixel from interpolated
normals (domain.framebuffer interpolates them), not at the vertices. So the
functions here work on whole spans of pixels at once: n vectors in an
(n, 3) array. Pure numpy, no Qt.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .geometry import Point
from .objects import Color


@dataclass(frozen=True)
class Light:
    """A point light, fixed in the world, with the scene's ambient light."""

    position: Point
    intensity: float = 1.0  # Il
    ambient: float = 1.0  # Ia: the ambient light's intensity


@dataclass(frozen=True)
class Material:
    """How a surface reflects light: the coefficients of the Phong model."""

    ambient: float = 0.2  # ka
    diffuse: float = 0.6  # kd
    specular: float = 0.4  # ks
    shininess: float = 20.0  # n: a larger n concentrates the highlight


def phong(
    color: Color,
    normals: np.ndarray,
    to_light: np.ndarray,
    to_viewer: np.ndarray,
    material: Material,
    light_intensity: float = 1.0,
    ambient_intensity: float = 1.0,
) -> np.ndarray:
    """The Phong colour of n pixels, an (n, 3) uint8 array.

    `normals`, `to_light` and `to_viewer` are (n, 3) arrays of directions,
    normalized here; the intensities are Il and Ia.
    """
    normals, to_light, to_viewer = (_unit(vectors) for vectors in (normals, to_light, to_viewer))
    n_dot_l = np.einsum("ij,ij->i", normals, to_light)
    lit = n_dot_l > 0
    reflected = 2 * n_dot_l[:, None] * normals - to_light
    r_dot_v = np.clip(np.einsum("ij,ij->i", reflected, to_viewer), 0, None)
    diffuse = light_intensity * material.diffuse * np.where(lit, n_dot_l, 0.0)
    specular = light_intensity * np.where(lit, material.specular * r_dot_v**material.shininess, 0.0)
    ambient = ambient_intensity * material.ambient
    surface = np.asarray(color, dtype=float)
    intensity = (ambient + diffuse)[:, None] * surface + specular[:, None] * 255
    return np.clip(np.rint(intensity), 0, 255).astype(np.uint8)


def _unit(vectors: np.ndarray) -> np.ndarray:
    """Each row scaled to length 1 (a zero row stays zero)."""
    lengths = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(lengths > 0, lengths, 1.0)
