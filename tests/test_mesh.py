"""Mesh (trabalho 3.0): a polygon mesh with faces, drawn as edges or filled."""

import math

import pytest

from domain.geometry import Point
from domain.objects import Mesh, ObjectType

# A cube of side 2 centered at the origin, faces wound counter-clockwise seen
# from outside (as Blender writes them), so their normals point out.
_CUBE_VERTICES = [
    Point(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)
]  # index = 4·(x > 0) + 2·(y > 0) + (z > 0)
_CUBE_FACES = [
    (0, 1, 3, 2),  # x = -1
    (4, 6, 7, 5),  # x = +1
    (0, 4, 5, 1),  # y = -1
    (2, 3, 7, 6),  # y = +1
    (0, 2, 6, 4),  # z = -1
    (1, 5, 7, 3),  # z = +1
]


def _cube() -> Mesh:
    return Mesh("cube", _CUBE_VERTICES, _CUBE_FACES)


def test_a_mesh_draws_as_its_edges_each_shared_edge_once():
    cube = _cube()
    assert cube.type is ObjectType.MESH
    edges = {frozenset((start.coords, end.coords)) for start, end in cube.to_segments()}
    assert len(cube.to_segments()) == len(edges) == 12
    # Every cube edge joins two corners one side length (2) apart.
    assert all(math.dist(start.coords, end.coords) == 2 for start, end in cube.to_segments())


def test_a_mesh_fills_as_triangles_fanned_from_each_face():
    pentagon = Mesh("p", [Point(math.cos(a), math.sin(a), 0) for a in range(5)], [(0, 1, 2, 3, 4)])
    assert pentagon.triangles() == [(0, 1, 2), (0, 2, 3), (0, 3, 4)]
    assert len(_cube().triangles()) == 12


def test_vertex_normals_of_a_closed_mesh_point_outward():
    # By symmetry each corner's normal averages its three faces evenly: the
    # corner's own direction from the center.
    for corner, normal in zip(_CUBE_VERTICES, _cube().vertex_normals()):
        expected = [c / math.sqrt(3) for c in corner.coords]
        assert normal == pytest.approx(expected)


def test_vertex_normals_weigh_larger_faces_more():
    # Two faces meet at the edge 0-1: a 1 x 1 square facing +z and a 1 x 3
    # rectangle facing +y. On that edge the bigger face pulls the normal 3:1.
    mesh = Mesh(
        "corner",
        [Point(0, 0, 0), Point(1, 0, 0), Point(1, 1, 0), Point(0, 1, 0), Point(1, 0, 3), Point(0, 0, 3)],
        [(0, 1, 2, 3), (0, 5, 4, 1)],
    )
    normal = mesh.vertex_normals()[0]
    assert normal == pytest.approx([0, 3 / math.sqrt(10), 1 / math.sqrt(10)])


def test_a_mesh_needs_valid_faces_of_3d_vertices():
    with pytest.raises(ValueError):
        Mesh("empty", _CUBE_VERTICES, [])
    with pytest.raises(ValueError):
        Mesh("sliver", _CUBE_VERTICES, [(0, 1)])
    with pytest.raises(ValueError):
        Mesh("dangling", _CUBE_VERTICES, [(0, 1, 8)])
    with pytest.raises(ValueError):
        Mesh("flat", [Point(0, 0), Point(1, 0), Point(0, 1)], [(0, 1, 2)])
