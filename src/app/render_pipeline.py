"""The render pipeline: the architectural spine of the whole SGI.

The pipeline is an ordered list of stages, not a monolithic render method. Each
trabalho *inserts a stage* rather than rewriting existing ones:

    1.1:         [ to_segments, normalize(identity), viewport ]
    + 1.3:       [ to_segments, normalize(SCN), viewport ]
    + 1.4:       [ to_segments, normalize, CLIP, viewport ]
    + 1.7:       [ to_segments, view, PROJECT, normalize, clip, viewport ]
    + 1.8:       same stages; PROJECT is parallel or perspective
    + 1.9:       same stages; a surface decomposes into its mesh's segments
    + 3.0:       [ ..., viewport, RASTER ] in the raster render modes

Going from 2D to 3D was literally "insert the PROJECT stage" -- seam #2 of the
2D->3D plan. In 1.7 the normalize stage became view (VRP/VPN/VUP) + PROJECT
(parallel orthogonal) + normalize, composed into one world -> SCN matrix per
frame (domain.normalization); clipping, the viewport and the GUI's drawing did
not change. In 1.8 the PROJECT stage takes the user's projection: the
perspective moves the COP (not the VRP) to the origin and divides by W, and
the mapping cuts away what lies behind the COP. Clipping stays 2D. In 1.9 a
bicubic Bézier surface is one more object type: each patch is sampled into a
grid of curves whose segments take the line-clipping branch, so no stage
changed.

The output is a list of neutral draw commands (DrawPoint / DrawLine). The GUI
executes those with drawPoint/drawLine only; it never learns the dimension of
the world, so a projected 3D cube arrives as the same DrawLines as a 2D square.

In 3.0 the raster stage (app.rasterizer) can execute the commands instead,
into a framebuffer. Asked for faces, the pipeline then emits a mesh's faces as
DrawTriangles -- not clipped, as the framebuffer's border clips each pixel --
in place of its edges, carrying what the raster stage interpolates across them.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from domain import clipping
from domain.clipping import LineClipper
from domain.display_file import DisplayFile
from domain.geometry import Vector, dot
from domain.normalization import (
    map_polygon_to_scn,
    map_segment_to_scn,
    map_to_scn,
    map_to_scn_with_w,
    world_to_scn_matrix,
)
from domain.objects import BLACK, Color, GraphicObject, Mesh, ObjectType
from domain.projection import ParallelProjection, Projection
from domain.viewport import ViewportTransform
from domain.window import Window

Matrix = list[list[float]]


@dataclass(frozen=True)
class DrawPoint:
    x: float
    y: float
    color: Color = BLACK


@dataclass(frozen=True)
class DrawLine:
    x1: float
    y1: float
    x2: float
    y2: float
    color: Color = BLACK


@dataclass(frozen=True)
class DrawPolygon:
    """A filled polygon (trabalho 1.4).

    Wireframe objects created as "filled" reach the GUI as this command so it can
    call the language's fill primitive. The vertices are already clipped and in
    pixels. Unfilled polygons still arrive as plain DrawLines, so the "only
    drawPoint/drawLine" rule holds everywhere except this one explicit fill case
    the 1.4 spec asks for.
    """

    points: tuple[tuple[float, float], ...] = field(default_factory=tuple)
    color: Color = BLACK


@dataclass(frozen=True)
class TriangleVertex:
    """A mesh vertex on its way to the raster stage (trabalho 3.0)."""

    x: float  # pixels
    y: float
    # 1/W: 1 in parallel; in perspective it weights the interpolation of
    # every value across the triangle, which is linear on screen only over W.
    inv_w: float
    # Distance in front of the viewer along the view direction: smaller is
    # nearer. Measured from the COP in perspective, from the VRP in parallel.
    depth: float
    # For Phong shading, in world coordinates: where the vertex is, its unit
    # normal and the direction toward the viewer -- the COP in perspective,
    # the VPN for parallel projectors.
    position: Vector
    normal: Vector
    to_viewer: Vector


@dataclass(frozen=True)
class DrawTriangle:
    """A filled mesh triangle (trabalho 3.0), for the raster stage only."""

    vertices: tuple[TriangleVertex, TriangleVertex, TriangleVertex]
    color: Color = BLACK


DrawCommand = DrawPoint | DrawLine | DrawPolygon | DrawTriangle


def render(
    display_file: DisplayFile,
    window: Window,
    viewport: ViewportTransform,
    line_clipper: LineClipper = LineClipper.COHEN_SUTHERLAND,
    projection: Projection = ParallelProjection(),
    mesh_faces: bool = False,
) -> list[DrawCommand]:
    """Run the pipeline and produce neutral draw commands.

    `mesh_faces` (trabalho 3.0, for the raster stage) emits each mesh as the
    DrawTriangles of its faces instead of the DrawLines of its edges.

    Stages, in order:
      1. to_segments  -- each object decomposes itself into world segments.
      2. view + PROJECT + normalize
                      -- map each endpoint world -> SCN: undo the window's 3D
                         placement (VRP/VPN/VUP), project onto the view plane --
                         parallel orthogonally (trabalho 1.7) or in perspective
                         from the COP (trabalho 1.8) -- and scale to [-1, 1]
                         (trabalho 1.3). One matrix, built once per frame, so
                         navigating never mutates world coordinates. In
                         perspective, what lies behind the COP is cut away
                         before the divide by W.
      3. CLIP         -- trim to the normalized [-1, 1] window (trabalho 1.4),
                         in 2D for both projections. Points, lines and polygons
                         each use their own technique; line clipping honours
                         the selected method.
      4. viewport     -- map each *surviving* SCN vertex to pixels.

    Clipping runs in SCN space, before the viewport, so the viewport transform is
    applied only to what the clip left behind -- the spec's requirement. 3D
    objects need no branch of their own: an Object3D is just segments, so it
    takes the line-clipping path like a wireframe, and so does the mesh of a
    surface (trabalho 1.9) and, by default, a Mesh (trabalho 3.0). The one
    exception is a Mesh asked for with `mesh_faces`: its faces skip the 2D clip,
    as the raster stage clips them pixel by pixel at the framebuffer's border.
    """
    scn = world_to_scn_matrix(window, projection)
    commands: list[DrawCommand] = []
    for obj in display_file:
        if mesh_faces and obj.type is ObjectType.MESH:
            _mesh_triangles(obj, scn, window, projection, viewport, commands)
        elif obj.type is ObjectType.POINT:
            _clip_point_object(obj, scn, viewport, commands)
        elif obj.type in (ObjectType.CURVE, ObjectType.BSPLINE):
            _clip_curve_object(obj, scn, viewport, commands)
        elif obj.filled and obj.type is ObjectType.WIREFRAME:
            _clip_filled_polygon(obj, scn, viewport, commands)
        else:
            _clip_line_object(obj, scn, viewport, line_clipper, commands)
    return commands


def _clip_point_object(
    obj: GraphicObject, scn: Matrix, viewport: ViewportTransform, out: list[DrawCommand]
) -> None:
    """Point clipping: keep the point only if it survives the clip window."""
    position = map_to_scn(scn, obj.coordinates[0])
    if position is None or clipping.clip_point(position) is None:
        return
    px, py = viewport.apply(position)
    out.append(DrawPoint(px, py, obj.color))


def _clip_curve_object(
    obj: GraphicObject, scn: Matrix, viewport: ViewportTransform, out: list[DrawCommand]
) -> None:
    """Curve clipping by the method from the slides (5.6): point-clip the
    generated points. Shared by Bézier curves (1.5) and B-Splines (1.6) -- both
    expose generated_points(), so this branch is dimension- and curve-agnostic.

    The curve is sampled into points, each mapped to SCN and tested with point
    clipping. A drawn segment is kept only where both of its endpoints survive,
    so the curve is drawn "até onde quero" -- runs of consecutive in-window
    points become DrawLines, and the parts leaving the window simply stop. This
    is the incremental point clipping the slides describe, not segment clipping
    against the border. In perspective, a point behind the COP counts as out.
    """
    scn_points = [map_to_scn(scn, point) for point in obj.generated_points()]
    inside = [p is not None and clipping.clip_point(p) is not None for p in scn_points]
    for i in range(len(scn_points) - 1):
        if not (inside[i] and inside[i + 1]):
            continue
        px1, py1 = viewport.apply(scn_points[i])
        px2, py2 = viewport.apply(scn_points[i + 1])
        out.append(DrawLine(px1, py1, px2, py2, obj.color))


def _clip_line_object(
    obj: GraphicObject,
    scn: Matrix,
    viewport: ViewportTransform,
    line_clipper: LineClipper,
    out: list[DrawCommand],
) -> None:
    """Line clipping for each of an object's segments with the chosen technique."""
    for start, end in obj.to_segments():
        scn_segment = map_segment_to_scn(scn, start, end)
        if scn_segment is None:  # wholly behind the COP
            continue
        clipped = clipping.clip_line(*scn_segment, line_clipper)
        if clipped is None:
            continue
        px1, py1 = viewport.apply(clipped[0])
        px2, py2 = viewport.apply(clipped[1])
        if px1 == px2 and py1 == py2:
            out.append(DrawPoint(px1, py1, obj.color))
        else:
            out.append(DrawLine(px1, py1, px2, py2, obj.color))


def _clip_filled_polygon(
    obj: GraphicObject, scn: Matrix, viewport: ViewportTransform, out: list[DrawCommand]
) -> None:
    """Polygon clipping (Sutherland-Hodgman) for a filled wireframe."""
    scn_vertices = map_polygon_to_scn(scn, obj.coordinates)
    clipped = clipping.sutherland_hodgman(scn_vertices)
    if len(clipped) < 3:  # nothing (or a degenerate sliver) left to fill
        return
    pixels = tuple(viewport.apply(vertex) for vertex in clipped)
    out.append(DrawPolygon(pixels, obj.color))


def _mesh_triangles(
    mesh: Mesh,
    scn: Matrix,
    window: Window,
    projection: Projection,
    viewport: ViewportTransform,
    out: list[DrawCommand],
) -> None:
    """A mesh's faces as triangles for the raster stage (trabalho 3.0).

    Each vertex is mapped once, shared by every triangle that uses it: to
    pixels, with its 1/W, its depth and what Phong shading needs.
    """
    origin = projection.view_origin(window)
    perspective = projection.center_of_projection(window) is not None
    vertices: list[TriangleVertex | None] = []
    for point, normal in zip(mesh.coordinates, mesh.vertex_normals()):
        mapped = map_to_scn_with_w(scn, point)
        if mapped is None:
            vertices.append(None)
            continue
        scn_point, w = mapped
        x, y = viewport.apply(scn_point)
        to_origin = tuple(o - p for o, p in zip(origin, point))
        to_viewer = to_origin if perspective else window.vpn
        depth = dot(to_origin, window.vpn)
        vertices.append(
            TriangleVertex(x, y, 1.0 / w, depth, point.coords, normal, to_viewer)
        )
    for triangle in mesh.triangles():
        corners = tuple(vertices[index] for index in triangle)
        # shortcut: a triangle with a corner behind the COP is dropped whole, not
        # cut at it; clip in homogeneous space if meshes up close must still draw.
        if None not in corners:
            out.append(DrawTriangle(corners, mesh.color))
