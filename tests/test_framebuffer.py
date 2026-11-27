"""The framebuffer (trabalho 3.0): clear, pixel, line, trapezoid, triangle, polygon."""

import numpy as np

from domain.framebuffer import Framebuffer, RasterVertex, flat

WHITE = (255, 255, 255)


def test_clear_paints_every_pixel_and_resets_depth_to_the_farthest():
    framebuffer = Framebuffer(4, 3)
    framebuffer.clear((10, 20, 30))
    assert framebuffer.color.shape == (3, 4, 3)
    assert (framebuffer.color == (10, 20, 30)).all()
    # "Não esqueça de considerar o buffer de profundidade na função de limpeza."
    assert (framebuffer.depth == np.inf).all()


def _painted(framebuffer: Framebuffer) -> set[tuple[int, int]]:
    """The (x, y) of every pixel no longer the cleared black."""
    ys, xs = np.nonzero(framebuffer.color.any(axis=2))
    return set(zip(xs.tolist(), ys.tolist()))


def test_set_pixel_paints_one_pixel_and_ignores_pixels_outside():
    framebuffer = Framebuffer(4, 3)
    framebuffer.set_pixel(1, 2, (255, 0, 0))
    # Outside on every side -- negative indices must not wrap to the far edge.
    for x, y in ((-1, 0), (0, -1), (4, 0), (0, 3)):
        framebuffer.set_pixel(x, y, (0, 255, 0))
    assert _painted(framebuffer) == {(1, 2)}
    assert tuple(framebuffer.color[2, 1]) == (255, 0, 0)


def test_draw_line_steps_one_pixel_per_column_on_a_shallow_slope():
    framebuffer = Framebuffer(8, 8)
    framebuffer.draw_line(0, 0, 6, 2, (255, 255, 255))
    # y = round(x / 3): the pixels nearest the ideal line, both ends included.
    assert _painted(framebuffer) == {(0, 0), (1, 0), (2, 1), (3, 1), (4, 1), (5, 2), (6, 2)}


def test_draw_line_steps_one_pixel_per_row_on_a_steep_slope():
    framebuffer = Framebuffer(8, 8)
    framebuffer.draw_line(0, 0, 2, 6, (255, 255, 255))
    assert _painted(framebuffer) == {(0, 0), (0, 1), (1, 2), (1, 3), (1, 4), (2, 5), (2, 6)}


def test_draw_line_is_the_same_drawn_backwards():
    forward, backward = Framebuffer(8, 8), Framebuffer(8, 8)
    forward.draw_line(1, 7, 6, 2, (255, 255, 255))
    backward.draw_line(6, 2, 1, 7, (255, 255, 255))
    assert _painted(forward) == _painted(backward)
    assert len(_painted(forward)) == 6


def test_draw_line_keeps_only_its_pixels_inside_the_framebuffer():
    framebuffer = Framebuffer(4, 3)
    framebuffer.draw_line(-3, 1, 2, 1, (255, 255, 255))
    assert _painted(framebuffer) == {(0, 1), (1, 1), (2, 1)}


def _edge(x0, y0, x1, y1, varyings=((), ())):
    return RasterVertex(x0, y0, varyings[0]), RasterVertex(x1, y1, varyings[1])


def test_fill_trapezoid_with_vertical_sides_is_a_rectangle_of_pixels():
    framebuffer = Framebuffer(8, 8)
    framebuffer.fill_trapezoid(1, 4, _edge(1, 1, 1, 4), _edge(5, 1, 5, 4), flat(WHITE))
    # Rows whose centers lie in [1, 4), columns whose centers lie in [1, 5).
    assert _painted(framebuffer) == {(x, y) for x in range(1, 5) for y in range(1, 4)}


def test_fill_trapezoid_follows_its_slanted_sides_row_by_row():
    # Top side x in [2, 4] at y = 0, bottom side x in [0, 6] at y = 4: area 16.
    framebuffer = Framebuffer(8, 8)
    framebuffer.fill_trapezoid(0, 4, _edge(2, 0, 0, 4), _edge(4, 0, 6, 4), flat(WHITE))
    rows = {0: range(2, 4), 1: range(1, 5), 2: range(1, 5), 3: range(0, 6)}
    assert _painted(framebuffer) == {(x, y) for y, xs in rows.items() for x in xs}


def test_fill_trapezoid_interpolates_the_varyings_to_each_pixel_center():
    # A varying worth 20x + 50y at the corners is worth 20x + 50y at every pixel
    # center (x + 0.5, y + 0.5) in between; the shader shows it as red.
    def red(varyings):
        return np.column_stack([varyings[:, 0], np.zeros((len(varyings), 2))]), None

    framebuffer = Framebuffer(4, 2)
    left = _edge(0, 0, 0, 2, ((0,), (100,)))
    right = _edge(4, 0, 4, 2, ((80,), (180,)))
    framebuffer.fill_trapezoid(0, 2, left, right, red)
    for x in range(4):
        for y in range(2):
            assert framebuffer.color[y, x, 0] == 20 * x + 50 * y + 35


def test_fill_trapezoid_keeps_only_its_pixels_inside_the_framebuffer():
    framebuffer = Framebuffer(4, 3)
    framebuffer.fill_trapezoid(-1, 2, _edge(-2, -1, -2, 2), _edge(3, -1, 3, 2), flat(WHITE))
    assert _painted(framebuffer) == {(x, y) for x in range(3) for y in range(2)}


def _triangle_pixels(framebuffer, a, b, c, shader=flat(WHITE)):
    framebuffer.clear()
    framebuffer.fill_triangle(RasterVertex(*a), RasterVertex(*b), RasterVertex(*c), shader)
    return _painted(framebuffer)


def _centers_inside(a, b, c, size):
    """Oracle: the pixels whose center is strictly inside triangle abc."""

    def side(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    inside = set()
    for x in range(size):
        for y in range(size):
            center = (x + 0.5, y + 0.5)
            sides = (side(a, b, center), side(b, c, center), side(c, a, center))
            if all(s > 0 for s in sides) or all(s < 0 for s in sides):
                inside.add((x, y))
    return inside


def test_fill_triangle_paints_the_pixels_whose_centers_it_covers():
    a, b, c = (0.3, 0.7), (7.6, 2.2), (2.9, 7.4)
    assert _triangle_pixels(Framebuffer(8, 8), a, b, c) == _centers_inside(a, b, c, 8)


def test_fill_triangle_does_not_depend_on_the_vertex_order():
    framebuffer = Framebuffer(8, 8)
    a, b, c = (0.3, 0.7), (7.6, 2.2), (2.9, 7.4)
    expected = _triangle_pixels(framebuffer, a, b, c)
    for order in ((a, c, b), (b, a, c), (b, c, a), (c, a, b), (c, b, a)):
        assert _triangle_pixels(framebuffer, *order) == expected


def test_triangles_sharing_an_edge_cover_it_without_gaps_or_overlaps():
    # A quadrilateral cut along its diagonal a-c: every pixel center inside
    # goes to exactly one of the two halves.
    framebuffer = Framebuffer(8, 8)
    a, b, c, d = (0.3, 0.7), (7.6, 1.2), (6.9, 7.4), (1.1, 6.8)
    first = _triangle_pixels(framebuffer, a, b, c)
    second = _triangle_pixels(framebuffer, a, c, d)
    assert not first & second
    assert first | second == _centers_inside(a, b, c, 8) | _centers_inside(a, c, d, 8)


def test_triangles_sharing_an_edge_through_pixel_centers_split_those_pixels():
    # The diagonal of this square runs through pixel centers: each goes to one half.
    framebuffer = Framebuffer(8, 8)
    first = _triangle_pixels(framebuffer, (0, 0), (8, 0), (8, 8))
    second = _triangle_pixels(framebuffer, (0, 0), (8, 8), (0, 8))
    assert not first & second
    assert first | second == {(x, y) for x in range(8) for y in range(8)}


def test_a_triangle_without_area_paints_nothing():
    assert _triangle_pixels(Framebuffer(8, 8), (1, 1), (4, 4), (7, 7)) == set()


RED, BLUE = (255, 0, 0), (0, 0, 255)


def _at_depth(color, depth):
    return lambda varyings: (color, np.full(len(varyings), float(depth)))


def _square(framebuffer, x0, y0, x1, y1, shader, depths=((), (), (), ())):
    """Fill the rectangle x0..x1, y0..y1 as two triangles; depths per corner."""
    a, b, c, d = (
        RasterVertex(x0, y0, depths[0]),
        RasterVertex(x1, y0, depths[1]),
        RasterVertex(x1, y1, depths[2]),
        RasterVertex(x0, y1, depths[3]),
    )
    framebuffer.fill_triangle(a, b, c, shader)
    framebuffer.fill_triangle(a, c, d, shader)


def test_the_nearer_fill_wins_whichever_is_drawn_first():
    for near_first in (True, False):
        framebuffer = Framebuffer(8, 8)
        framebuffer.clear()
        draws = [(0, 0, 6, 6, _at_depth(RED, 2.0)), (2, 2, 8, 8, _at_depth(BLUE, 5.0))]
        for draw in draws if near_first else reversed(draws):
            _square(framebuffer, *draw)
        assert tuple(framebuffer.color[3, 3]) == RED  # the overlap
        assert tuple(framebuffer.color[7, 7]) == BLUE
        assert framebuffer.depth[3, 3] == 2.0


def test_clearing_forgets_the_depths_drawn_before():
    framebuffer = Framebuffer(8, 8)
    _square(framebuffer, 0, 0, 8, 8, _at_depth(RED, 1.0))
    framebuffer.clear()
    _square(framebuffer, 0, 0, 8, 8, _at_depth(BLUE, 9.0))
    assert (framebuffer.color == BLUE).all()


def test_depth_is_tested_per_pixel_so_crossing_fills_cut_each_other():
    # Red slopes from depth 0 at x = 0 to 8 at x = 8; blue sits flat at depth 4:
    # red is nearer left of x = 4, blue right of it.
    def red(varyings):
        return RED, varyings[:, 0]

    framebuffer = Framebuffer(8, 8)
    framebuffer.clear()
    _square(framebuffer, 0, 0, 8, 8, red, depths=((0,), (8,), (8,), (0,)))
    _square(framebuffer, 0, 0, 8, 8, _at_depth(BLUE, 4.0))
    assert all(tuple(framebuffer.color[y, x]) == RED for x in range(4) for y in range(8))
    assert all(tuple(framebuffer.color[y, x]) == BLUE for x in range(4, 8) for y in range(8))


def _even_odd_inside(points, size):
    """Oracle: pixel centers inside by ray casting (odd crossings to the right)."""
    inside = set()
    for x in range(size):
        for y in range(size):
            cx, cy = x + 0.5, y + 0.5
            crossings = 0
            for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
                if (y0 <= cy) != (y1 <= cy):
                    if x0 + (cy - y0) * (x1 - x0) / (y1 - y0) > cx:
                        crossings += 1
            if crossings % 2:
                inside.add((x, y))
    return inside


def _polygon_pixels(points, size):
    framebuffer = Framebuffer(size, size)
    framebuffer.fill_polygon(points, WHITE)
    return _painted(framebuffer)


def test_fill_polygon_paints_a_convex_polygon():
    points = [(0.3, 2.2), (4.1, 0.4), (7.6, 3.3), (6.2, 7.5), (1.4, 6.9)]
    assert _polygon_pixels(points, 8) == _even_odd_inside(points, 8)


def test_fill_polygon_leaves_the_notch_of_a_concave_polygon_empty():
    arch = [(0.3, 0.3), (7.7, 0.3), (7.7, 7.7), (5.3, 7.7), (5.3, 2.7), (2.7, 2.7), (2.7, 7.7), (0.3, 7.7)]
    painted = _polygon_pixels(arch, 8)
    assert painted == _even_odd_inside(arch, 8)
    assert not painted & {(x, y) for x in (3, 4) for y in range(3, 8)}


def test_fill_polygon_fills_a_self_crossing_polygon_by_the_even_odd_rule():
    bowtie = [(0.3, 0.3), (7.7, 7.7), (7.7, 0.3), (0.3, 7.7)]
    assert _polygon_pixels(bowtie, 8) == _even_odd_inside(bowtie, 8)
    # A pentagram: its inner pentagon is crossed twice, so it stays empty.
    star = [(6.13, 0.41), (9.37, 10.62), (0.71, 4.33), (11.52, 4.29), (2.83, 10.58)]
    painted = _polygon_pixels(star, 12)
    assert painted == _even_odd_inside(star, 12)
    assert (6, 6) not in painted
