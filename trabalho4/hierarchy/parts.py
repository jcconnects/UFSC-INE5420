"""Mesh parts: the pieces of a model, each hung on a skeleton joint.

The Blender script writes the character as an OBJ with one object per joint,
its coordinates already in that joint's frame, and the colors in the MTL. Here
they become flat-shaded faces grouped by joint, ready to be drawn in the
joint's frame during the matrix-stack traversal.
"""

from __future__ import annotations

from dataclasses import dataclass

from .skeleton import Vec3


@dataclass(frozen=True)
class Face:
    color: Vec3
    normal: Vec3
    vertices: list[Vec3]


def load_parts(obj_text: str, mtl_text: str) -> dict[str, list[Face]]:
    """Faces of each OBJ object (named after a joint), with the MTL's diffuse colors."""
    colors = _colors(mtl_text)
    positions: list[Vec3] = []
    normals: list[Vec3] = []
    parts: dict[str, list[Face]] = {}
    faces: list[Face] = []
    color: Vec3 = (0.8, 0.8, 0.8)
    for line in obj_text.splitlines():
        keyword, _, rest = line.strip().partition(" ")
        if keyword == "o":
            faces = parts.setdefault(rest.strip(), [])
        elif keyword == "usemtl":
            color = colors.get(rest.strip(), color)
        elif keyword == "v":
            positions.append(_vector(rest))
        elif keyword == "vn":
            normals.append(_vector(rest))
        elif keyword == "f":
            corners = [corner.split("/") for corner in rest.split()]
            normal = normals[int(corners[0][2]) - 1] if len(corners[0]) == 3 and corners[0][2] else (0.0, 1.0, 0.0)
            faces.append(Face(color, normal, [positions[int(corner[0]) - 1] for corner in corners]))
    return parts


def _colors(mtl_text: str) -> dict[str, Vec3]:
    colors: dict[str, Vec3] = {}
    name = ""
    for line in mtl_text.splitlines():
        keyword, _, rest = line.strip().partition(" ")
        if keyword == "newmtl":
            name = rest.strip()
        elif keyword == "Kd":
            colors[name] = _vector(rest)
    return colors


def _vector(text: str) -> Vec3:
    x, y, z = (float(value) for value in text.split()[:3])
    return x, y, z
