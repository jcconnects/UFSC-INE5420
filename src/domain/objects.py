"""Graphic objects stored in the display file.

The hierarchy the spec implies: Point / Line / Wireframe. It only grows in
later trabalhos (Curve2D in 1.5, BSpline in 1.6, Object3D in 1.7, BezierSurface
in 1.9, BSplineSurface in 1.10, Mesh in 3.0).

Every object implements `to_segments()`, which decomposes it into line
segments. This is the guarantee that keeps the renderer trivial forever: the
GUI only ever draws points and lines (a hard spec requirement), so wireframes,
curves, surfaces and projected 3D objects all funnel through this one method.
Objects hold *world* coordinates and know nothing about the screen or window.

`Point2D`'s name is a historical label for the single-point object, not a
dimension claim: its coordinates are dimension-agnostic (see geometry.Point).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum

from . import bspline, bspline_surface, curves, surfaces
from .geometry import Point, Vector, centroid, cross, normalized
from .surfaces import Patch


class ObjectType(Enum):
    POINT = "point"
    LINE = "line"
    WIREFRAME = "wireframe"
    CURVE = "curve"
    BSPLINE = "bspline"
    OBJECT3D = "object3d"
    SURFACE = "surface"
    BSPLINE_SURFACE = "bspline_surface"
    MESH = "mesh"


Segment = tuple[Point, Point]

# RGB colour in the 0-255 range. Trabalho 1.2 lets the user pick a paint colour
# per object at creation; it colours only the lines/borders (polygons stay
# unfilled). RGB is the standard the spec wants for later .obj I/O.
Color = tuple[int, int, int]
BLACK: Color = (0, 0, 0)


class GraphicObject(ABC):
    """Base for anything the display file can hold."""

    def __init__(
        self,
        name: str,
        coordinates: list[Point],
        color: Color = BLACK,
        filled: bool = False,
    ) -> None:
        self.name = name
        self.coordinates = coordinates
        self.color = color
        # Trabalho 1.4: a closed object may be drawn filled with the language's
        # fill primitive instead of as a wireframe. Only polygons honour it;
        # points and lines have no interior, so it stays False for them.
        self.filled = filled

    @property
    @abstractmethod
    def type(self) -> ObjectType:
        ...

    @abstractmethod
    def to_segments(self) -> list[Segment]:
        """Decompose the object into line segments for drawing."""
        ...

    @property
    def dimension(self) -> int:
        """Spatial dimension of the vertices (3 for everything the GUI builds)."""
        return self.coordinates[0].dimension

    def center(self) -> Point:
        """Geometric center (centroid) of the object's vertices.

        Used from trabalho 1.2 on for scaling/rotation about the object center.
        """
        return centroid(self.coordinates)

    def transform(self, matrix) -> None:
        """Apply a homogeneous matrix in place to every vertex."""
        self.coordinates = [point.transformed(matrix) for point in self.coordinates]


class Point2D(GraphicObject):  # noqa: N801 - domain name, not a dimension claim
    """A single drawable point. (Name kept generic; dimension lives in coords.)"""

    def __init__(self, name: str, position: Point, color: Color = BLACK) -> None:
        super().__init__(name, [position], color)

    @property
    def type(self) -> ObjectType:
        return ObjectType.POINT

    def to_segments(self) -> list[Segment]:
        # A point has no length; represent it as a degenerate segment so the
        # renderer can draw it with a single drawPoint call.
        p = self.coordinates[0]
        return [(p, p)]


class Line(GraphicObject):
    """A straight segment between exactly two points."""

    def __init__(self, name: str, start: Point, end: Point, color: Color = BLACK) -> None:
        super().__init__(name, [start, end], color)

    @property
    def type(self) -> ObjectType:
        return ObjectType.LINE

    def to_segments(self) -> list[Segment]:
        return [(self.coordinates[0], self.coordinates[1])]


class Wireframe(GraphicObject):
    """A polygon as a list of interconnected points (open polyline for now).

    Named Wireframe per the spec. Closes back to the first vertex when it has
    three or more points, matching a polygon; two points degenerate to a line.
    """

    def __init__(
        self, name: str, points: list[Point], color: Color = BLACK, filled: bool = False
    ) -> None:
        if len(points) < 2:
            raise ValueError("a wireframe needs at least two points")
        super().__init__(name, points, color, filled)

    @property
    def type(self) -> ObjectType:
        return ObjectType.WIREFRAME

    def to_segments(self) -> list[Segment]:
        pts = self.coordinates
        segments = [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
        if len(pts) >= 3:  # close the polygon
            segments.append((pts[-1], pts[0]))
        return segments


class Curve2D(GraphicObject):
    """One or more cubic Bézier curves chained with at least G(0) continuity.

    Holds the flat list of control points (world coordinates). A valid chain has
    4, 7, 10, ... points: four for the first segment, three more per additional
    segment, with each join point shared -- so continuity is at least G(0), the
    spec's minimum. `curves.sample_curve` turns the control points into the
    generated polyline; `to_segments()` connects consecutive generated points so
    the curve draws (and clips) as line segments like every other object.

    Named Curve2D per the spec; the control points are still dimension-agnostic
    Points, so nothing here blocks a future 3D curve.
    """

    # k: how finely each segment is sampled (step t = 1/k). Fixed here rather
    # than exposed in the GUI -- the spec asks for the curve and its clipping,
    # not a tunable resolution.
    STEPS_PER_SEGMENT = 40

    def __init__(self, name: str, control_points: list[Point], color: Color = BLACK) -> None:
        if curves.segment_count(len(control_points)) == 0:
            raise ValueError(
                "a curve needs 4, 7, 10, ... control points for chained "
                f"Bézier segments (got {len(control_points)})"
            )
        super().__init__(name, control_points, color)

    @property
    def type(self) -> ObjectType:
        return ObjectType.CURVE

    def generated_points(self) -> list[Point]:
        """The sampled polyline points, used both to draw and to clip the curve."""
        return curves.sample_curve(self.coordinates, self.STEPS_PER_SEGMENT)

    def to_segments(self) -> list[Segment]:
        points = self.generated_points()
        return [(points[i], points[i + 1]) for i in range(len(points) - 1)]


class BSpline(GraphicObject):
    """A uniform cubic B-Spline drawn by Forward Differences (trabalho 1.6).

    Holds the flat list of control points (world coordinates). Any 4 or more
    points are valid: the curve has N-3 segments, each a sliding window of four
    consecutive points, so it grows one segment per extra point (contrast
    Curve2D's 4, 7, 10, ... Bézier chain). A uniform B-Spline does not interpolate
    its endpoints. `bspline.sample_bspline` turns the control points into the
    generated polyline via Forward Differences; `to_segments()` connects
    consecutive generated points so the B-Spline draws (and clips) as line
    segments like every other object -- so the pipeline reuses the curve branch
    and the GUI is untouched.

    Control points are dimension-agnostic Points, so nothing here blocks a future
    3D B-Spline.
    """

    # k: how finely each segment is sampled (step t = 1/k). Fixed here, not
    # exposed in the GUI -- the spec asks for the curve and the Forward
    # Differences method, not a tunable resolution. Matches Curve2D.
    STEPS_PER_SEGMENT = 40

    def __init__(self, name: str, control_points: list[Point], color: Color = BLACK) -> None:
        if bspline.segment_count(len(control_points)) == 0:
            raise ValueError(
                "a B-Spline needs at least 4 control points "
                f"(got {len(control_points)})"
            )
        super().__init__(name, control_points, color)

    @property
    def type(self) -> ObjectType:
        return ObjectType.BSPLINE

    def generated_points(self) -> list[Point]:
        """The sampled polyline points, used both to draw and to clip the curve."""
        return bspline.sample_bspline(self.coordinates, self.STEPS_PER_SEGMENT)

    def to_segments(self) -> list[Segment]:
        points = self.generated_points()
        return [(points[i], points[i + 1]) for i in range(len(points) - 1)]


class Object3D(GraphicObject):
    """A 3D wireframe model (trabalho 1.7): a list of segments of 3D points.

    The spec's Objeto3D: it "possui uma lista de segmentos de reta constituídos
    por um par de Pontos3D". The segments are kept literally, as pairs of 3D
    Points; `coordinates` holds them flattened (start, end, start, end, ...) so
    the inherited `transform` moves every endpoint with one matrix -- the three
    basic transforms and the rotation about an arbitrary axis are all just
    matrices from domain.transforms. A vertex shared by several segments is
    stored once per segment and moves identically in each.

    It draws (and clips) through `to_segments()` like every other object, so the
    pipeline projects it to the view plane and the GUI still only draws lines.
    """

    def __init__(self, name: str, segments: list[Segment], color: Color = BLACK) -> None:
        if not segments:
            raise ValueError("a 3D object needs at least one segment")
        endpoints = [point for segment in segments for point in segment]
        if any(point.dimension != 3 for point in endpoints):
            raise ValueError("a 3D object needs 3D points (x, y, z)")
        super().__init__(name, endpoints, color)

    @classmethod
    def from_points(cls, name: str, points: list[Point], color: Color = BLACK) -> Object3D:
        """Build from a flat point list read in consecutive pairs.

        The typed input `(x1,y1,z1),(x2,y2,z2),(x3,y3,z3),(x4,y4,z4)` is the two
        segments P1-P2 and P3-P4, so the count must be even.
        """
        if len(points) % 2:
            raise ValueError(
                "a 3D object takes its points in pairs, one segment per pair "
                f"(got {len(points)} points)"
            )
        return cls(name, list(zip(points[0::2], points[1::2])), color)

    @property
    def type(self) -> ObjectType:
        return ObjectType.OBJECT3D

    @property
    def segments(self) -> list[Segment]:
        points = self.coordinates
        return [(points[i], points[i + 1]) for i in range(0, len(points), 2)]

    def to_segments(self) -> list[Segment]:
        return self.segments

    def vertices(self) -> list[Point]:
        """Distinct vertices, in first-seen order (shared endpoints counted once)."""
        return _distinct(self.coordinates)

    def center(self) -> Point:
        """Centroid of the distinct vertices.

        Averaging the raw endpoints would weight each corner by how many
        segments meet there, pulling the "object center" pivot off-center.
        """
        return centroid(self.vertices())


class BezierSurface(GraphicObject):
    """A bicubic Bézier surface (trabalho 1.9): a list of patches ("retalhos").

    The spec represents a surface by its geometry matrices, one 4x4 matrix of
    control points per patch. `coordinates` holds them flattened, 16 points per
    patch, row by row, so the inherited `transform` moves every control point
    with one matrix, exactly as for Object3D. A control point shared by two
    patches is stored once per patch and moves identically in each.

    `to_segments()` samples each patch on a grid (surfaces.sample_patch) and
    connects neighbouring grid points: the grid's rows are curves of constant
    s, its columns curves of constant t. So the surface draws (and clips) as
    line segments like every other object, and the pipeline needs no new stage.
    """

    # n: each patch is sampled on an (n+1) x (n+1) grid, step 1/n in s and t.
    # Fixed here, not exposed in the GUI -- the same call as for the curves.
    STEPS_PER_PATCH = 10

    def __init__(self, name: str, patches: list[Patch], color: Color = BLACK) -> None:
        if not patches:
            raise ValueError("a surface needs at least one patch")
        if any(len(patch) != 4 or any(len(row) != 4 for row in patch) for patch in patches):
            raise ValueError("each patch needs 4 rows of 4 control points (16 points)")
        control_points = [point for patch in patches for row in patch for point in row]
        super().__init__(name, control_points, color)

    @classmethod
    def from_rows(cls, name: str, rows: list[list[Point]], color: Color = BLACK) -> BezierSurface:
        """Build from the typed matrix rows, 16 control points at a time.

        The typed input `(x11,y11,z11),...;(x21,y21,z21),...;...` has 4 points
        per row; every 4 rows make one patch (4 rows = 1 patch, 8 rows = 2, ...).
        """
        if not rows or len(rows) % 4:
            raise ValueError(
                "a surface takes its rows 4 at a time, one patch per 4 rows "
                f"(got {len(rows)} rows)"
            )
        return cls(name, [rows[i : i + 4] for i in range(0, len(rows), 4)], color)

    @property
    def type(self) -> ObjectType:
        return ObjectType.SURFACE

    @property
    def patches(self) -> list[Patch]:
        rows = [self.coordinates[i : i + 4] for i in range(0, len(self.coordinates), 4)]
        return [rows[i : i + 4] for i in range(0, len(rows), 4)]

    def to_segments(self) -> list[Segment]:
        segments: list[Segment] = []
        for patch in self.patches:
            grid = surfaces.sample_patch(patch, self.STEPS_PER_PATCH)
            # Rows are the curves of constant s; columns (the transposed grid)
            # the curves of constant t.
            for curve in grid + list(zip(*grid)):
                segments.extend(zip(curve, curve[1:]))
        return segments

    def vertices(self) -> list[Point]:
        """Distinct control points, in first-seen order (shared ones counted once)."""
        return _distinct(self.coordinates)

    def center(self) -> Point:
        """Centroid of the distinct control points (see Object3D.center)."""
        return centroid(self.vertices())


class BSplineSurface(GraphicObject):
    """A bicubic B-Spline surface drawn by Forward Differences (trabalho 1.10).

    Holds one m x n control net, 4x4 up to 20x20, flattened row by row in
    `coordinates` (with its row length in `columns`), so the inherited
    `transform` moves every control point with one matrix. Its patches are
    the net's sliding 4x4 sub-matrices (bspline_surface.submatrices), so
    neighbouring patches share control points without storing them twice.

    `to_segments()` draws each patch as its curves of constant s and t,
    computed by Forward Differences (bspline_surface.patch_curves), so the
    surface draws (and clips) as line segments like every other object.
    """

    MIN_SIZE = 4
    MAX_SIZE = 20
    # n: each patch draws n+1 curves per parameter, n steps each. A B-Spline
    # patch spans one cell of its net where a Bézier patch spans three, so 6
    # is still denser than BezierSurface's 10 and keeps the largest net (289
    # patches) at ~24k segments, about 0.3 s a frame.
    STEPS_PER_PATCH = 6

    def __init__(self, name: str, control_net: list[list[Point]], color: Color = BLACK) -> None:
        rows = len(control_net)
        columns = len(control_net[0]) if control_net else 0
        if any(len(row) != columns for row in control_net):
            raise ValueError("every row of the control matrix needs the same number of points")
        if not (
            self.MIN_SIZE <= rows <= self.MAX_SIZE and self.MIN_SIZE <= columns <= self.MAX_SIZE
        ):
            raise ValueError(
                f"a B-Spline surface takes a control matrix from {self.MIN_SIZE}x"
                f"{self.MIN_SIZE} to {self.MAX_SIZE}x{self.MAX_SIZE} (got {rows}x{columns})"
            )
        super().__init__(name, [point for row in control_net for point in row], color)
        self.columns = columns

    @property
    def type(self) -> ObjectType:
        return ObjectType.BSPLINE_SURFACE

    @property
    def control_net(self) -> list[list[Point]]:
        points = self.coordinates
        return [points[i : i + self.columns] for i in range(0, len(points), self.columns)]

    @property
    def patches(self) -> list[Patch]:
        """The geometry matrices: one 4x4 sub-matrix of the net per patch."""
        return bspline_surface.submatrices(self.control_net)

    def to_segments(self) -> list[Segment]:
        segments: list[Segment] = []
        for patch in self.patches:
            for curve in bspline_surface.patch_curves(patch, self.STEPS_PER_PATCH):
                segments.extend(zip(curve, curve[1:]))
        return segments


class Mesh(GraphicObject):
    """A polygon mesh (trabalho 3.0): vertices and the faces between them.

    What a modelling tool exports as .obj faces (`f`). `coordinates` holds each
    vertex once, so the inherited `transform` moves them all with one matrix;
    `faces` lists each face's vertex indices, counter-clockwise seen from
    outside (the .obj convention), so a face's normal points out by the
    right-hand rule.

    In wireframe a mesh draws (and clips) through `to_segments()` like every
    other object: its edges, each shared edge once -- the Object3D that .obj
    faces loaded as until trabalho 1.10. The raster stage fills it instead, as
    `triangles()` shaded with `vertex_normals()`.
    """

    def __init__(
        self, name: str, vertices: list[Point], faces: list[tuple[int, ...]], color: Color = BLACK
    ) -> None:
        if not faces:
            raise ValueError("a mesh needs at least one face")
        if any(len(face) < 3 for face in faces):
            raise ValueError("each face of a mesh needs at least 3 vertices")
        if any(not 0 <= index < len(vertices) for face in faces for index in face):
            raise ValueError("a face refers to a vertex the mesh does not have")
        if any(vertex.dimension != 3 for vertex in vertices):
            raise ValueError("a mesh needs 3D points (x, y, z)")
        super().__init__(name, vertices, color)
        self.faces = [tuple(face) for face in faces]

    @property
    def type(self) -> ObjectType:
        return ObjectType.MESH

    def to_segments(self) -> list[Segment]:
        """The faces' edges; an edge two faces share is drawn once."""
        edges: dict[frozenset[int], Segment] = {}
        for face in self.faces:
            for a, b in zip(face, face[1:] + face[:1]):
                edges.setdefault(frozenset((a, b)), (self.coordinates[a], self.coordinates[b]))
        return list(edges.values())

    def triangles(self) -> list[tuple[int, int, int]]:
        """Each face fanned into triangles from its first vertex (faces are convex)."""
        return [
            (face[0], face[i], face[i + 1]) for face in self.faces for i in range(1, len(face) - 1)
        ]

    def vertex_normals(self) -> list[Vector]:
        """The unit normal at each vertex: its faces' normals, weighted by area.

        Phong shading interpolates these across each face. Summing each face's
        area normal (its normal scaled by twice its area) weighs a big face more
        than a sliver. A vertex no face uses gets the zero vector.
        """
        sums: list[Vector] = [(0.0, 0.0, 0.0)] * len(self.coordinates)
        for face in self.faces:
            area_normal = _area_normal([self.coordinates[index] for index in face])
            for index in face:
                sums[index] = tuple(s + n for s, n in zip(sums[index], area_normal))
        return [normalized(total) if any(total) else total for total in sums]


def _area_normal(polygon: list[Point]) -> Vector:
    """A planar polygon's normal scaled to twice its area: its fan's cross products summed."""
    origin = polygon[0].coords
    total: Vector = (0.0, 0.0, 0.0)
    for p, q in zip(polygon[1:], polygon[2:]):
        to_p = tuple(a - o for a, o in zip(p.coords, origin))
        to_q = tuple(a - o for a, o in zip(q.coords, origin))
        total = tuple(t + c for t, c in zip(total, cross(to_p, to_q)))
    return total


def _distinct(points: list[Point]) -> list[Point]:
    """The points without repeats, in first-seen order."""
    unique: dict[tuple[float, ...], Point] = {}
    for point in points:
        unique.setdefault(point.coords, point)
    return list(unique.values())
