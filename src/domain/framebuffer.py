"""The framebuffer: the pixels the raster stage draws into (trabalho 3.0).

Until trabalho 1.10 the GUI drew the pipeline's points, lines and polygons
with Qt's own primitives. Trabalho 3.0 draws them here instead, into memory
the SGI owns: a colour buffer of RGB pixels and a depth buffer (the Z-buffer)
holding, per pixel, the depth of what was drawn there. The GUI only shows the
finished colour buffer.

Pixel (x, y) is the unit square [x, x+1) x [y, y+1), y growing downward like
the viewport's pixels, and it is sampled at its center (x + 0.5, y + 0.5).
Every write is bounds-checked, so the framebuffer's own border clips
whatever crosses it.

Depth: smaller is nearer, and `clear` resets every pixel to the farthest
value, infinity -- "nothing drawn here yet".

Filling: the primitive is the aligned trapezoid -- the region between two
horizontal lines and two edges. A triangle splits into two of them and a
polygon into a stack of them. Each vertex carries `varyings`, values that
are interpolated to every pixel center the fill covers (as a GLSL `varying`
is, from the vertex to the fragment shader); a shader then turns each
pixel's varyings into its colour and, optionally, its depth. The fill rule
covers the pixels whose centers lie in [top, bottom) x [left, right), so two
fills sharing an edge leave no gap and paint no pixel twice.

Pure: numpy arrays, no Qt.
"""

from __future__ import annotations

import math
from typing import Callable, NamedTuple, Sequence

import numpy as np

from .objects import BLACK, Color


class RasterVertex(NamedTuple):
    """A vertex in pixel coordinates, with the values to interpolate across fills."""

    x: float
    y: float
    varyings: tuple[float, ...] = ()


# An edge of a fill, from its upper end to its lower end.
Edge = tuple[RasterVertex, RasterVertex]

# Turns the varyings of n pixels, an (n, k) array, into their colours -- one
# colour for all, or an (n, 3) array -- and their depths, an (n,) array, or
# None to paint without the depth test.
Shader = Callable[[np.ndarray], tuple[Color | np.ndarray, np.ndarray | None]]


def flat(color: Color) -> Shader:
    """The shader that paints every pixel one colour, without the depth test."""
    return lambda varyings: (color, None)


class Framebuffer:
    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.color = np.zeros((height, width, 3), dtype=np.uint8)
        self.depth = np.full((height, width), np.inf)

    def clear(self, color: Color = BLACK) -> None:
        """Paint every pixel `color` and reset the whole depth buffer."""
        self.color[:] = color
        self.depth[:] = np.inf

    def set_pixel(self, x: int, y: int, color: Color) -> None:
        """Paint pixel (x, y); a pixel outside the framebuffer is clipped away."""
        if 0 <= x < self.width and 0 <= y < self.height:
            self.color[y, x] = color

    def draw_line(self, x0: int, y0: int, x1: int, y1: int, color: Color) -> None:
        """Bresenham's line from pixel (x0, y0) to pixel (x1, y1), both ends drawn.

        Integer arithmetic only. `error` tracks how far the next pixel strays
        from the ideal line; each step moves along x, along y or both,
        whichever keeps it smallest -- the course's decision variable p,
        generalized to every octant.
        """
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        step_x = 1 if x0 < x1 else -1
        step_y = 1 if y0 < y1 else -1
        error = dx + dy
        xs, ys = [x0], [y0]
        while (x0, y0) != (x1, y1):
            doubled = 2 * error
            if doubled >= dy:
                error += dy
                x0 += step_x
            if doubled <= dx:
                error += dx
                y0 += step_y
            xs.append(x0)
            ys.append(y0)
        self._paint(np.array(xs), np.array(ys), color)

    def fill_trapezoid(
        self, y_top: float, y_bottom: float, left: Edge, right: Edge, shader: Shader
    ) -> None:
        """Fill the aligned trapezoid between y_top and y_bottom, `left` and `right`.

        Scanline by scanline: each pixel row whose center lies between the two
        horizontal sides meets the edges at x_left and x_right, and the span of
        pixel centers between them is filled. The varyings are interpolated
        down each edge to the row, then across the span to each pixel. All the
        rows are worked out at once, as arrays, rather than one at a time.
        """
        rows = np.arange(
            max(math.ceil(y_top - 0.5), 0), min(math.ceil(y_bottom - 0.5), self.height)
        )
        if rows.size == 0:
            return
        centers_y = rows + 0.5
        left_x, left_varyings = _edge_at(left, centers_y)
        right_x, right_varyings = _edge_at(right, centers_y)
        first = np.clip(np.ceil(left_x - 0.5), 0, self.width).astype(int)
        stop = np.clip(np.ceil(right_x - 0.5), 0, self.width).astype(int)
        columns = np.arange(first.min(), stop.max())
        row_index, column_index = np.nonzero(
            (columns >= first[:, None]) & (columns < stop[:, None])
        )
        if row_index.size == 0:
            return
        xs, ys = columns[column_index], rows[row_index]
        # A row with pixels has x_left < x_right, so the span is never empty.
        across = (xs + 0.5 - left_x[row_index]) / (right_x - left_x)[row_index]
        varyings = left_varyings[row_index] + across[:, None] * (
            right_varyings - left_varyings
        )[row_index]
        self._shade(xs, ys, *shader(varyings))

    def fill_triangle(
        self, a: RasterVertex, b: RasterVertex, c: RasterVertex, shader: Shader
    ) -> None:
        """Fill a triangle as two aligned trapezoids, split at its middle vertex.

        Sorted top to bottom, a-c is the long edge, spanning the whole height;
        the middle vertex b splits the other side into a-b above its height and
        b-c below it. The upper trapezoid (its top side shrunk to the point a)
        lies between a-c and a-b, the lower one (its bottom side shrunk to c)
        between a-c and b-c.
        """
        a, b, c = sorted((a, b, c), key=lambda vertex: vertex.y)
        # Which side of the long edge the middle vertex is on (> 0: right, as
        # screen y grows downward); 0 means no area to fill.
        turn = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x)
        if turn == 0:
            return
        long_edge = (a, c)
        if turn > 0:
            self.fill_trapezoid(a.y, b.y, long_edge, (a, b), shader)
            self.fill_trapezoid(b.y, c.y, long_edge, (b, c), shader)
        else:
            self.fill_trapezoid(a.y, b.y, (a, b), long_edge, shader)
            self.fill_trapezoid(b.y, c.y, (b, c), long_edge, shader)

    def fill_polygon(self, points: Sequence[tuple[float, float]], color: Color) -> None:
        """Fill a closed polygon -- convex, concave or self-crossing -- in one colour.

        The scanline algorithm, slab by slab: cut the polygon into horizontal
        slabs at every height where an edge starts, ends or crosses another.
        Inside a slab no edge starts, ends or crosses, so the edges through it
        keep their left-to-right order, and pairing them in that order -- 1st
        with 2nd, 3rd with 4th, ... (the even-odd rule) -- gives the slab's
        aligned trapezoids.
        """
        vertices = [RasterVertex(x, y) for x, y in points]
        edges = [
            (p, q) if p.y < q.y else (q, p)
            for p, q in zip(vertices, vertices[1:] + vertices[:1])
            if p.y != q.y  # a horizontal edge only bounds slabs
        ]
        heights = sorted({vertex.y for vertex in vertices} | _crossing_heights(edges))
        shader = flat(color)
        for y_top, y_bottom in zip(heights, heights[1:]):
            middle = (y_top + y_bottom) / 2
            through = sorted(
                (edge for edge in edges if edge[0].y <= middle < edge[1].y),
                key=lambda edge: _x_at(edge, middle),
            )
            for left, right in zip(through[0::2], through[1::2]):
                self.fill_trapezoid(y_top, y_bottom, left, right, shader)

    def _paint(self, xs: np.ndarray, ys: np.ndarray, color: Color) -> None:
        """Paint the given pixels, clipping away the ones outside."""
        inside = (xs >= 0) & (xs < self.width) & (ys >= 0) & (ys < self.height)
        self.color[ys[inside], xs[inside]] = color

    def _shade(
        self,
        xs: np.ndarray,
        ys: np.ndarray,
        colors: Color | np.ndarray,
        depths: np.ndarray | None,
    ) -> None:
        """Write shaded pixels (all inside), behind the depth test when given depths.

        The Z-buffer test: a pixel is written only where it is nearer than what
        the depth buffer holds there, and then its depth replaces that value.
        """
        if depths is not None:
            nearer = depths < self.depth[ys, xs]
            xs, ys = xs[nearer], ys[nearer]
            self.depth[ys, xs] = depths[nearer]
            if np.ndim(colors) == 2:
                colors = colors[nearer]
        self.color[ys, xs] = colors


def _edge_at(edge: Edge, ys: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Where an edge crosses each height in `ys`: its x and its varyings there."""
    start, end = edge
    along = (ys - start.y) / (end.y - start.y)
    start_varyings = np.asarray(start.varyings, dtype=float)
    end_varyings = np.asarray(end.varyings, dtype=float)
    x = start.x + along * (end.x - start.x)
    return x, start_varyings + along[:, None] * (end_varyings - start_varyings)


def _x_at(edge: Edge, y: float) -> float:
    start, end = edge
    return start.x + (y - start.y) / (end.y - start.y) * (end.x - start.x)


def _crossing_heights(edges: list[Edge]) -> set[float]:
    """The heights where two edges cross each other (a self-crossing polygon)."""
    heights: set[float] = set()
    for index, (p, q) in enumerate(edges):
        for r, s in edges[index + 1 :]:
            # p + t (q - p) = r + u (s - r), solved with 2D cross products.
            denominator = (q.x - p.x) * (s.y - r.y) - (q.y - p.y) * (s.x - r.x)
            if denominator == 0:  # parallel
                continue
            t = ((r.x - p.x) * (s.y - r.y) - (r.y - p.y) * (s.x - r.x)) / denominator
            u = ((r.x - p.x) * (q.y - p.y) - (r.y - p.y) * (q.x - p.x)) / denominator
            if 0 < t < 1 and 0 < u < 1:
                heights.add(p.y + t * (q.y - p.y))
    return heights
