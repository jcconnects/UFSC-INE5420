"""The raster stage (trabalho 3.0): draw commands -> pixels in a framebuffer.

The pipeline's last stage, appended after the viewport: instead of handing the
neutral draw commands to Qt, it draws them itself into a domain.framebuffer,
which the GUI only displays. One render mode per part of the trabalho:

    RASTER   (3.1)  points, Bresenham lines, filled polygons and mesh faces,
                    in display-file order, with no depth check
    ZBUFFER  (3.2)  the same, with mesh faces depth-tested in the Z-buffer
    PHONG    (3.3)  the same, with mesh faces lit per pixel by Phong

WIREFRAME is the SGI of trabalhos 1.x, drawn by the GUI without this stage.
"""

from __future__ import annotations

import math
from enum import Enum

import numpy as np

from domain.framebuffer import Framebuffer, RasterVertex, Shader, flat
from domain.geometry import Point
from domain.lighting import Material, phong
from domain.objects import Color

from .render_pipeline import (
    DrawCommand,
    DrawLine,
    DrawPoint,
    DrawPolygon,
    DrawTriangle,
    TriangleVertex,
)


class RenderMode(Enum):
    WIREFRAME = "Wireframe"
    RASTER = "Raster (no depth)"
    ZBUFFER = "Z-buffer"
    PHONG = "Phong"


def rasterize(
    commands: list[DrawCommand],
    width: int,
    height: int,
    mode: RenderMode,
    light: Point,
    material: Material,
) -> Framebuffer:
    """Draw the commands, in order, into a cleared width x height framebuffer.

    `light` (a point light's world position) and `material` shade the mesh
    faces in PHONG mode.
    """
    framebuffer = Framebuffer(width, height)
    framebuffer.clear()
    for command in commands:
        if isinstance(command, DrawTriangle):
            corners = (_raster_vertex(vertex, mode) for vertex in command.vertices)
            framebuffer.fill_triangle(*corners, _shader(command.color, mode, light, material))
        elif isinstance(command, DrawPolygon):
            framebuffer.fill_polygon(command.points, command.color)
        elif isinstance(command, DrawLine):
            framebuffer.draw_line(
                *_pixel(command.x1, command.y1), *_pixel(command.x2, command.y2), command.color
            )
        elif isinstance(command, DrawPoint):
            framebuffer.set_pixel(*_pixel(command.x, command.y), command.color)
    return framebuffer


def _raster_vertex(vertex: TriangleVertex, mode: RenderMode) -> RasterVertex:
    """A triangle corner with the varyings its render mode interpolates.

    In perspective, values are linear on screen only once divided by W, so each
    is carried as value/W next to 1/W, and the shader divides them back.
    """
    if mode is RenderMode.RASTER:
        return RasterVertex(vertex.x, vertex.y)
    values = (vertex.depth,)
    if mode is RenderMode.PHONG:
        values += (*vertex.position, *vertex.normal, *vertex.to_viewer)
    inv_w = vertex.inv_w
    return RasterVertex(vertex.x, vertex.y, (inv_w, *(value * inv_w for value in values)))


def _shader(color: Color, mode: RenderMode, light: Point, material: Material) -> Shader:
    if mode is RenderMode.RASTER:
        return flat(color)

    def shade(varyings: np.ndarray):
        # (value/W) / (1/W): each pixel's true, perspective-correct values.
        values = varyings[:, 1:] / varyings[:, :1]
        depth = values[:, 0]
        if mode is RenderMode.ZBUFFER:
            return color, depth
        position, normal, to_viewer = values[:, 1:4], values[:, 4:7], values[:, 7:10]
        to_light = np.asarray(light.coords) - position
        return phong(color, normal, to_light, to_viewer, material), depth

    return shade


def _pixel(x: float, y: float) -> tuple[int, int]:
    """The pixel a point falls in: pixel (i, j) covers [i, i+1) x [j, j+1)."""
    return math.floor(x), math.floor(y)
