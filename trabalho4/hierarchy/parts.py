"""Mesh parts: the pieces of a model, each hung on a skeleton joint.

The Blender script writes the character as an OBJ with one object per joint,
its coordinates already in that joint's frame, and the colors in the MTL. Here
they become flat-shaded faces grouped by joint, ready to be drawn in the
joint's frame during the matrix-stack traversal.

A material with a texture image (the MTL's map_Kd) gives its faces texture
coordinates by planar projection: each face is projected onto the plane its
normal looks at the most, in tiles of TEXTURE_TILE meters, so a cloth keeps one
scale on every piece, however Blender stretched the primitive it came from.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from .skeleton import Vec3

UV = tuple[float, float]
TEXTURE_TILE = 0.25  # meters of surface one repeat of a texture covers


@dataclass(frozen=True)
class Face:
    color: Vec3
    normal: Vec3
    vertices: list[Vec3]
    texture: str | None = None  # image file of the material's map_Kd
    uvs: tuple[UV, ...] = ()  # one per vertex, when there is a texture


def load_parts(obj_text: str, mtl_text: str, folder: str = "") -> dict[str, list[Face]]:
    """Faces of each OBJ object (named after a joint), with the MTL's diffuse colors and textures.

    Texture files (map_Kd) are relative to the MTL, whose directory is `folder`.
    """
    materials = _materials(mtl_text, folder)
    positions: list[Vec3] = []
    normals: list[Vec3] = []
    parts: dict[str, list[Face]] = {}
    faces: list[Face] = []
    color: Vec3 = (0.8, 0.8, 0.8)
    texture: str | None = None
    for line in obj_text.splitlines():
        keyword, _, rest = line.strip().partition(" ")
        if keyword == "o":
            faces = parts.setdefault(rest.strip(), [])
        elif keyword == "usemtl":
            color, texture = materials.get(rest.strip(), (color, texture))
        elif keyword == "v":
            positions.append(_vector(rest))
        elif keyword == "vn":
            normals.append(_vector(rest))
        elif keyword == "f":
            corners = [corner.split("/") for corner in rest.split()]
            normal = normals[int(corners[0][2]) - 1] if len(corners[0]) == 3 and corners[0][2] else (0.0, 1.0, 0.0)
            vertices = [positions[int(corner[0]) - 1] for corner in corners]
            faces.append(Face(color, normal, vertices, texture, planar_uvs(vertices, normal) if texture else ()))
    return parts


def planar_uvs(vertices: list[Vec3], normal: Vec3, tile: float = TEXTURE_TILE) -> tuple[UV, ...]:
    """Texture coordinates of a face projected onto the plane facing its normal's dominant axis, in tiles."""
    facing = max(range(3), key=lambda axis: abs(normal[axis]))
    u, v = ((2, 1), (0, 2), (0, 1))[facing]  # facing x: (z, y); facing y: (x, z); facing z: (x, y)
    return tuple((vertex[u] / tile, vertex[v] / tile) for vertex in vertices)


def _materials(mtl_text: str, folder: str) -> dict[str, tuple[Vec3, str | None]]:
    """Each material's diffuse color (Kd) and diffuse texture file (map_Kd), if it has one."""
    colors: dict[str, Vec3] = {}
    textures: dict[str, str] = {}
    name = ""
    for line in mtl_text.splitlines():
        keyword, _, rest = line.strip().partition(" ")
        if keyword == "newmtl":
            name = rest.strip()
        elif keyword == "Kd":
            colors[name] = _vector(rest)
        elif keyword == "map_Kd":
            textures[name] = os.path.join(folder, rest.strip())
    return {name: (color, textures.get(name)) for name, color in colors.items()}


def _vector(text: str) -> Vec3:
    x, y, z = (float(value) for value in text.split()[:3])
    return x, y, z
