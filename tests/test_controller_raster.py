"""The controller's raster stage (trabalho 3.0): render modes end to end.

With margin 0 the 100 x 100 framebuffer is the whole subcanvas: the default
window [-100, 100]^2 maps world x to pixel (x + 100) / 2 and world y to
pixel (100 - y) / 2.
"""

import numpy as np

from app.controller import Controller
from app.rasterizer import RenderMode
from domain.geometry import Point
from domain.lighting import Light, Material
from domain.objects import Mesh, ObjectType
from domain.projection import ParallelProjection, PerspectiveProjection

RED, BLUE = (255, 0, 0), (0, 0, 255)
PROJECTIONS = (ParallelProjection(), PerspectiveProjection(200))


def _painted(framebuffer) -> set[tuple[int, int]]:
    ys, xs = np.nonzero(framebuffer.color.any(axis=2))
    return set(zip(xs.tolist(), ys.tolist()))


def _raster(controller: Controller, mode: RenderMode = RenderMode.RASTER, size: int = 100):
    controller.set_render_mode(mode)
    return controller.render_frame(size, size)


def test_the_framebuffer_covers_the_subcanvas():
    framebuffer = Controller().render_frame(300, 200, margin=20)
    assert (framebuffer.width, framebuffer.height) == (160, 160)


def test_raster_mode_draws_the_worlds_lines_pixel_by_pixel():
    controller = Controller()
    controller.add_object("rail", ObjectType.LINE, "(-50, 0),(50, 0)", RED)
    framebuffer = _raster(controller)
    assert _painted(framebuffer) == {(x, 50) for x in range(25, 76)}
    assert tuple(framebuffer.color[50, 40]) == RED


def test_raster_mode_fills_a_filled_polygon_after_clipping_it():
    controller = Controller()
    # Half of it lies right of the window: clipped at x = 100 (pixel 100).
    controller.add_object("slab", ObjectType.WIREFRAME, "(0,-50),(300,-50),(300,50),(0,50)", RED, True)
    painted = _painted(_raster(controller))
    assert painted == {(x, y) for x in range(50, 100) for y in range(25, 75)}


def _tile(name, x0, y0, x1, y1, z, color) -> Mesh:
    """A square mesh facing +z, toward the default window's viewer."""
    corners = [Point(x0, y0, z), Point(x1, y0, z), Point(x1, y1, z), Point(x0, y1, z)]
    return Mesh(name, corners, [(0, 1, 2, 3)], color)


def _two_tiles(controller: Controller, near_first: bool) -> None:
    """A red tile on z = 0 overlapped by a blue one nearer the viewer, on z = 30."""
    far = _tile("far", -60, -60, 20, 20, 0, RED)
    near = _tile("near", -20, -20, 60, 60, 30, BLUE)
    for tile in (near, far) if near_first else (far, near):
        controller.display_file.add(tile)


def test_raster_mode_fills_mesh_faces_in_drawing_order_with_no_depth_check():
    for projection in PROJECTIONS:
        for near_first in (True, False):
            controller = Controller()
            controller.set_projection(projection)
            _two_tiles(controller, near_first)
            # The overlap shows whichever tile was drawn last.
            last = RED if near_first else BLUE
            assert tuple(_raster(controller).color[50, 50]) == last


def test_zbuffer_mode_shows_the_nearer_face_whatever_the_drawing_order():
    for projection in PROJECTIONS:
        for near_first in (True, False):
            controller = Controller()
            controller.set_projection(projection)
            _two_tiles(controller, near_first)
            framebuffer = _raster(controller, RenderMode.ZBUFFER)
            assert tuple(framebuffer.color[50, 50]) == BLUE  # the overlap
            assert tuple(framebuffer.color[75, 25]) == RED  # the far tile alone


def _lit_tile(light: Point) -> Controller:
    """A white 160 x 160 tile on the window plane, in perspective (COP at z = 200)."""
    controller = Controller()
    controller.set_projection(PerspectiveProjection(200))
    controller.set_material(Material(ambient=0.1, diffuse=0.5, specular=0.2, shininess=10))
    controller.set_light(Light(light))
    controller.display_file.add(_tile("tile", -80, -80, 80, 80, 0, (255, 255, 255)))
    return controller


def test_phong_mode_lights_every_pixel_by_the_course_formula():
    # Expected values: the course formula worked out independently at each
    # pixel center's world point (x, y, 0), with N = (0, 0, 1), L toward the
    # light and V toward the COP.
    framebuffer = _raster(_lit_tile(Point(0, 0, 50)), RenderMode.PHONG)
    assert abs(int(framebuffer.color[50, 50, 0]) - 203.631) <= 1  # under the light
    # At (79, 79, 0) the light and the viewer are oblique and the highlight
    # gone: per-pixel lighting, not the vertices' colours interpolated.
    assert abs(int(framebuffer.color[10, 89, 0]) - 77.583) <= 1


def test_phong_mode_leaves_a_face_lit_from_behind_with_ambient_light_only():
    framebuffer = _raster(_lit_tile(Point(0, 0, -50)), RenderMode.PHONG)
    assert abs(int(framebuffer.color[50, 50, 0]) - 0.1 * 255) <= 1


def test_a_face_reaching_behind_the_cop_is_dropped_not_mirrored():
    controller = Controller()
    controller.set_projection(PerspectiveProjection(200))  # COP at z = 200
    controller.display_file.add(
        Mesh("spike", [Point(-50, -50, 0), Point(50, -50, 0), Point(0, 0, 300)], [(0, 1, 2)], RED)
    )
    controller.display_file.add(_tile("tile", -20, -20, 20, 20, 0, BLUE))
    painted = _painted(_raster(controller, RenderMode.ZBUFFER))
    assert painted == {(x, y) for x in range(40, 60) for y in range(40, 60)}


def test_geometry_on_the_window_border_lands_on_the_last_pixels():
    # The window is closed: x = 100 and y = -100 map to pixel 100 of a 100-pixel
    # framebuffer, which must still draw, in the last column and row.
    controller = Controller()
    controller.add_object("right", ObjectType.LINE, "(100, -50),(100, 50)", RED)
    controller.add_object("bottom", ObjectType.LINE, "(-50, -100),(50, -100)", RED)
    painted = _painted(_raster(controller))
    assert {(99, y) for y in range(25, 76)} <= painted
    assert {(x, 99) for x in range(25, 76)} <= painted


def test_wireframe_mode_rasterizes_a_mesh_as_its_edges():
    controller = Controller()
    controller.display_file.add(_tile("tile", -50, -50, 50, 50, 0, RED))
    painted = _painted(_raster(controller, RenderMode.WIREFRAME))
    assert (25, 50) in painted and (50, 25) in painted  # on the edges
    assert (50, 50) not in painted  # not filled
