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
from domain.lighting import Light, Material, phong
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
    light: Light,
    material: Material,
) -> Framebuffer:
    """Draw the commands, in order, into a cleared width x height framebuffer.

    `light` and `material` shade the mesh faces in PHONG mode.
    """
    framebuffer = Framebuffer(width, height)
    framebuffer.clear()
    for command in commands:
        if isinstance(command, DrawTriangle):
            _fill_triangle(framebuffer, command, mode, light, material)
        elif isinstance(command, DrawPolygon):
            framebuffer.fill_polygon(command.points, command.color)
        elif isinstance(command, DrawLine):
            framebuffer.draw_line(
                *_pixel(framebuffer, command.x1, command.y1),
                *_pixel(framebuffer, command.x2, command.y2),
                command.color,
            )
        elif isinstance(command, DrawPoint):
            framebuffer.set_pixel(*_pixel(framebuffer, command.x, command.y), command.color)
    return framebuffer


def _fill_triangle(
    framebuffer: Framebuffer,
    triangle: DrawTriangle,
    mode: RenderMode,
    light: Light,
    material: Material,
) -> None:
    """Fill a mesh triangle the way the render mode asks.

    Each mode pairs the values it interpolates across the triangle with the
    shader that reads them, so the two always agree.
    """
    corners, color = triangle.vertices, triangle.color
    if mode is RenderMode.PHONG:
        values = [(v.depth, *v.position, *v.normal, *v.to_viewer) for v in corners]
        shader = _lit(color, light, material)
    elif mode is RenderMode.ZBUFFER:
        values = [(v.depth,) for v in corners]
        shader = _depth_tested(color)
    else:  # RASTER: one flat colour, no depth check
        values = [() for _ in corners]
        shader = flat(color)
    framebuffer.fill_triangle(
        *(_carrying(vertex, vertex_values) for vertex, vertex_values in zip(corners, values)),
        shader,
    )


def _carrying(vertex: TriangleVertex, values: tuple[float, ...]) -> RasterVertex:
    """A triangle corner carrying `values` across the fill, perspective-correctly.

    In perspective a value is linear on screen only once divided by W, so each
    travels as value/W after 1/W, and the shader divides them back.
    """
    inv_w = vertex.inv_w
    return RasterVertex(vertex.x, vertex.y, (inv_w, *(value * inv_w for value in values)))


def _true_values(varyings: np.ndarray) -> np.ndarray:
    """(value/W) / (1/W): each pixel's own values, without the 1/W column."""
    return varyings[:, 1:] / varyings[:, :1]


def _depth_tested(color: Color) -> Shader:
    """One flat colour behind the Z-buffer test; the varyings are (1/W, depth/W)."""
    return lambda varyings: (color, _true_values(varyings)[:, 0])


def _lit(color: Color, light: Light, material: Material) -> Shader:
    """Phong-lit pixels behind the Z-buffer test.

    The varyings are 1/W, then depth, position, normal and direction to the
    viewer, each divided by W.
    """

    def shade(varyings: np.ndarray):
        values = _true_values(varyings)
        depth, position = values[:, 0], values[:, 1:4]
        normal, to_viewer = values[:, 4:7], values[:, 7:10]
        to_light = np.asarray(light.position.coords) - position
        colors = phong(
            color, normal, to_light, to_viewer, material, light.intensity, light.ambient
        )
        return colors, depth

    return shade


def _pixel(framebuffer: Framebuffer, x: float, y: float) -> tuple[int, int]:
    """The pixel a point falls in: pixel (i, j) covers [i, i+1) x [j, j+1).

    The clip window is closed, so geometry on its right or bottom border --
    exactly at the framebuffer's width or height -- belongs to the last column
    or row; the clamp also absorbs rounding just outside either side.
    """
    column = min(max(math.floor(x), 0), framebuffer.width - 1)
    row = min(max(math.floor(y), 0), framebuffer.height - 1)
    return column, row
