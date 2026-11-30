"""Solids and textures for the fixed-function pipeline, drawn live or baked.

Unit solids -- cube, cylinder, cone, sphere, gable -- are recorded once into
display lists; a scene places copies with the matrix stack (push, translate,
rotate, scale, pop) and `place`, which is that whole move for one solid.

The same scene code runs in two ways. Live, every call goes to OpenGL: that is
how the moving parts are drawn each frame. Baked (`bake`), the calls go to a
matrix stack kept here in Python instead: each solid's vertices are carried
through it into world space, sorted by texture, and recorded with vertex
arrays as a handful of big draws. Still scenery made of thousands of placed
solids then costs a few draw calls a frame instead of thousands.

While a scene is recorded `bare`, nothing sets a color or binds a texture, so
the very same drawing replays flattened into a shadow of a single color.
Textures are painted with QPainter and uploaded with mipmaps, so they hold up
at grazing angles.
"""

from __future__ import annotations

import ctypes
import math
from array import array
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial

from OpenGL.error import GLError
from OpenGL.GL import (
    GL_COLOR_ARRAY,
    GL_COMPILE,
    GL_FLOAT,
    GL_LINEAR,
    GL_LINEAR_MIPMAP_LINEAR,
    GL_NORMAL_ARRAY,
    GL_POLYGON,
    GL_QUADS,
    GL_REPEAT,
    GL_RGBA,
    GL_TEXTURE_2D,
    GL_TEXTURE_COORD_ARRAY,
    GL_TEXTURE_MAG_FILTER,
    GL_TEXTURE_MIN_FILTER,
    GL_TEXTURE_WRAP_S,
    GL_TEXTURE_WRAP_T,
    GL_TRIANGLES,
    GL_UNSIGNED_BYTE,
    GL_VERTEX_ARRAY,
    glBegin,
    glBindTexture,
    glCallList,
    glColor3f,
    glColorPointer,
    glDisable,
    glDisableClientState,
    glDrawArrays,
    glEnable,
    glEnableClientState,
    glEnd,
    glEndList,
    glGenLists,
    glGenTextures,
    glNewList,
    glNormal3f,
    glNormalPointer,
    glPopMatrix,
    glPushMatrix,
    glRotatef,
    glScalef,
    glTexCoord2f,
    glTexCoordPointer,
    glTexParameterf,
    glTexParameteri,
    glTranslatef,
    glVertex3f,
    glVertexPointer,
)
from OpenGL.GLU import gluBuild2DMipmaps
from PyQt6.QtGui import QImage

Vec3 = tuple[float, float, float]
Color = tuple[float, float, float]
UV = tuple[float, float]
Mesh = list[tuple[Vec3, Vec3]]  # (normal, position), three by three: triangles
MAX_ANISOTROPY = 0x84FE  # GL_TEXTURE_MAX_ANISOTROPY_EXT: sharper textures seen edge-on
IDENTITY = (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)

# (normal, corners) of each face of the unit cube centered at the origin.
CUBE_FACES = (
    ((1, 0, 0), ((0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (0.5, 0.5, 0.5), (0.5, -0.5, 0.5))),
    ((-1, 0, 0), ((-0.5, -0.5, 0.5), (-0.5, 0.5, 0.5), (-0.5, 0.5, -0.5), (-0.5, -0.5, -0.5))),
    ((0, 1, 0), ((-0.5, 0.5, -0.5), (-0.5, 0.5, 0.5), (0.5, 0.5, 0.5), (0.5, 0.5, -0.5))),
    ((0, -1, 0), ((-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, -0.5, 0.5), (-0.5, -0.5, 0.5))),
    ((0, 0, 1), ((-0.5, -0.5, 0.5), (0.5, -0.5, 0.5), (0.5, 0.5, 0.5), (-0.5, 0.5, 0.5))),
    ((0, 0, -1), ((0.5, -0.5, -0.5), (-0.5, -0.5, -0.5), (-0.5, 0.5, -0.5), (0.5, 0.5, -0.5))),
)


@dataclass
class _Batch:
    positions: array = field(default_factory=lambda: array("f"))
    normals: array = field(default_factory=lambda: array("f"))
    colors: array = field(default_factory=lambda: array("f"))
    uvs: array = field(default_factory=lambda: array("f"))


@dataclass
class _Baking:
    """The matrix stack and the vertices of a scene being baked."""

    matrix: tuple[float, ...] = IDENTITY  # row-major
    stack: list[tuple[float, ...]] = field(default_factory=list)
    color: Color = (1.0, 1.0, 1.0)
    texture: int | None = None
    batches: dict[int | None, _Batch] = field(default_factory=dict)


_bare = False  # recording a shadow: no colors, no textures
_baking: _Baking | None = None
_meshes: dict[int, Mesh] = {}  # each unit solid's triangles, by its display list


@contextmanager
def bare() -> Iterator[None]:
    """Record drawings without colors or textures, for a shadow drawn in a color of its own."""
    global _bare
    _bare = True
    try:
        yield
    finally:
        _bare = False


def bake(draw: Callable[[], None]) -> None:
    """Run a still scene's drawing on the Python matrix stack, then record it as a few vertex-array draws."""
    global _baking
    _baking = _Baking()
    try:
        draw()
        batches = _baking.batches
    finally:
        _baking = None
    for texture, batch in batches.items():
        _draw_batch(texture, batch)


# -- the matrix stack: OpenGL's, or the baking one ---------------------------------------------


def push() -> None:
    if _baking is None:
        glPushMatrix()
    else:
        _baking.stack.append(_baking.matrix)


def pop() -> None:
    if _baking is None:
        glPopMatrix()
    else:
        _baking.matrix = _baking.stack.pop()


def translate(x: float, y: float, z: float) -> None:
    if _baking is None:
        glTranslatef(x, y, z)
    else:
        _baking.matrix = _multiply(_baking.matrix, (1.0, 0.0, 0.0, x, 0.0, 1.0, 0.0, y, 0.0, 0.0, 1.0, z, 0.0, 0.0, 0.0, 1.0))


def rotate(degrees: float, x: float, y: float, z: float) -> None:
    """Turn about the axis (x, y, z), counterclockwise looking down it -- glRotatef's matrix."""
    if _baking is None:
        glRotatef(degrees, x, y, z)
        return
    length = math.sqrt(x * x + y * y + z * z)
    x, y, z = x / length, y / length, z / length
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    t = 1.0 - c
    _baking.matrix = _multiply(_baking.matrix, (
        t * x * x + c, t * x * y - s * z, t * x * z + s * y, 0.0,
        t * x * y + s * z, t * y * y + c, t * y * z - s * x, 0.0,
        t * x * z - s * y, t * y * z + s * x, t * z * z + c, 0.0,
        0.0, 0.0, 0.0, 1.0,
    ))


def scale(x: float, y: float, z: float) -> None:
    if _baking is None:
        glScalef(x, y, z)
    else:
        _baking.matrix = _multiply(_baking.matrix, (x, 0.0, 0.0, 0.0, 0.0, y, 0.0, 0.0, 0.0, 0.0, z, 0.0, 0.0, 0.0, 0.0, 1.0))


def paint(color: Color) -> None:
    if _bare:
        return
    if _baking is None:
        glColor3f(*color)
    else:
        _baking.color = color


@contextmanager
def textured(texture: int) -> Iterator[None]:
    """Draw with a texture modulating the lit white surface (plain, when recording bare)."""
    if _bare:
        yield
        return
    if _baking is not None:
        before = _baking.color, _baking.texture
        _baking.color, _baking.texture = (1.0, 1.0, 1.0), texture
        try:
            yield
        finally:
            _baking.color, _baking.texture = before
        return
    glColor3f(1.0, 1.0, 1.0)
    glEnable(GL_TEXTURE_2D)
    glBindTexture(GL_TEXTURE_2D, texture)
    try:
        yield
    finally:
        glDisable(GL_TEXTURE_2D)


# -- solids ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Solids:
    """Display lists of the unit solids."""

    cube: int  # 1 x 1 x 1, centered at the origin
    cylinder: int  # radius 1, from y = 0 up to y = 1
    cone: int  # base of radius 1 at y = 0, apex at y = 1
    sphere: int  # radius 1, centered at the origin
    ball: int  # a coarser sphere, for small round things there are many of
    gable: int  # roof prism: base 1 x 1 at y = 0, ridge along z at y = 1

    @classmethod
    def compile(cls) -> Solids:
        meshes = (_cube_mesh(), _cylinder_mesh(20), _cone_mesh(20), _sphere_mesh(14, 9), _sphere_mesh(8, 6), _gable_mesh())
        lists = []
        for mesh in meshes:
            display_list = compile_list(partial(_draw_mesh, mesh))
            _meshes[display_list] = mesh
            lists.append(display_list)
        return cls(*lists)


def place(solid: int, at: Vec3, size: Vec3, color: Color | None = None, turn: float = 0.0, tilt: float = 0.0, roll: float = 0.0) -> None:
    """One copy of a unit solid: moved to `at`, turned about y, tilted about x, rolled about z, then scaled."""
    push()
    translate(*at)
    if turn:
        rotate(turn, 0.0, 1.0, 0.0)
    if tilt:
        rotate(tilt, 1.0, 0.0, 0.0)
    if roll:
        rotate(roll, 0.0, 0.0, 1.0)
    scale(*size)
    if color is not None:
        paint(color)
    if _baking is None:
        glCallList(solid)
    else:
        _bake_triangles([(normal, position, None) for normal, position in _meshes[solid]])
    pop()


def quad(corners: Sequence[Vec3], normal: Vec3) -> None:
    polygon(corners, normal)


def polygon(points: Sequence[Vec3], normal: Vec3) -> None:
    """A flat convex polygon."""
    if _baking is not None:
        _bake_triangles([(normal, points[k], None) for i in range(1, len(points) - 1) for k in (0, i, i + 1)])
        return
    glBegin(GL_POLYGON)
    glNormal3f(*normal)
    for point in points:
        glVertex3f(*point)
    glEnd()


def textured_quad(corners: Sequence[Vec3], normal: Vec3, uv: Sequence[UV]) -> None:
    if _baking is not None:
        _bake_triangles([(normal, corners[k], uv[k]) for k in (0, 1, 2, 0, 2, 3)])
        return
    glBegin(GL_QUADS)
    glNormal3f(*normal)
    for (u, v), corner in zip(uv, corners):
        glTexCoord2f(u, v)
        glVertex3f(*corner)
    glEnd()


def textured_box(center: Vec3, size: Vec3, texture: int, repeat: float) -> None:
    """A box whose texture tiles every `repeat` meters on each face, instead of stretching."""
    cx, cy, cz = center
    sx, sy, sz = size
    with textured(texture):
        for normal, corners in CUBE_FACES:
            # the two coordinates in the face's own plane, in meters
            uv = [((z * sz, y * sy) if normal[0] else (x * sx, z * sz) if normal[1] else (x * sx, y * sy)) for x, y, z in corners]
            textured_quad(
                [(cx + x * sx, cy + y * sy, cz + z * sz) for x, y, z in corners],
                (float(normal[0]), float(normal[1]), float(normal[2])),
                [(u / repeat, v / repeat) for u, v in uv],
            )


def compile_list(draw: Callable[[], None]) -> int:
    """Record a drawing into a display list, replayed with glCallList."""
    display_list = glGenLists(1)
    glNewList(display_list, GL_COMPILE)
    draw()
    glEndList()
    return display_list


def upload_texture(image: QImage) -> int:
    """Upload a painted image as a repeating, mipmapped texture."""
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    pixels = image.constBits()
    pixels.setsize(image.sizeInBytes())
    texture = int(glGenTextures(1))
    glBindTexture(GL_TEXTURE_2D, texture)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_REPEAT)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR)
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR)
    try:
        glTexParameterf(GL_TEXTURE_2D, MAX_ANISOTROPY, 8.0)
    except GLError:  # shortcut: no anisotropic filtering on this driver, so plain mipmaps it is
        pass
    gluBuild2DMipmaps(GL_TEXTURE_2D, GL_RGBA, image.width(), image.height(), GL_RGBA, GL_UNSIGNED_BYTE, bytes(pixels))
    glBindTexture(GL_TEXTURE_2D, 0)
    return texture


# -- baking ------------------------------------------------------------------------------------


def _bake_triangles(vertices: Sequence[tuple[Vec3, Vec3, UV | None]]) -> None:
    """Carry (normal, position, uv) triangles through the baking matrix into the batch of the current texture."""
    assert _baking is not None
    m = _baking.matrix
    # Normals go through the cofactors of the 3x3 part (the inverse transpose, up to a positive scale).
    a, b, c, d, e, f, g, h, i = m[0], m[1], m[2], m[4], m[5], m[6], m[8], m[9], m[10]
    cofactors = (e * i - f * h, f * g - d * i, d * h - e * g, c * h - b * i, a * i - c * g, b * g - a * h, b * f - c * e, c * d - a * f, a * e - b * d)
    sign = 1.0 if a * cofactors[0] + b * cofactors[1] + c * cofactors[2] >= 0 else -1.0
    batch = _baking.batches.setdefault(_baking.texture, _Batch())
    color = _baking.color
    for (nx, ny, nz), (x, y, z), uv in vertices:
        batch.positions.extend((m[0] * x + m[1] * y + m[2] * z + m[3], m[4] * x + m[5] * y + m[6] * z + m[7], m[8] * x + m[9] * y + m[10] * z + m[11]))
        tx = sign * (cofactors[0] * nx + cofactors[1] * ny + cofactors[2] * nz)
        ty = sign * (cofactors[3] * nx + cofactors[4] * ny + cofactors[5] * nz)
        tz = sign * (cofactors[6] * nx + cofactors[7] * ny + cofactors[8] * nz)
        length = math.sqrt(tx * tx + ty * ty + tz * tz) or 1.0
        batch.normals.extend((tx / length, ty / length, tz / length))
        batch.colors.extend(color)
        batch.uvs.extend(uv or (0.0, 0.0))


def _draw_batch(texture: int | None, batch: _Batch) -> None:
    """One vertex-array draw; inside a display list, its vertices are copied into the list."""
    arrays = [(GL_VERTEX_ARRAY, glVertexPointer, 3, batch.positions), (GL_NORMAL_ARRAY, glNormalPointer, 0, batch.normals)]
    if not _bare:
        arrays.append((GL_COLOR_ARRAY, glColorPointer, 3, batch.colors))
    if texture is not None:
        arrays.append((GL_TEXTURE_COORD_ARRAY, glTexCoordPointer, 2, batch.uvs))
        glEnable(GL_TEXTURE_2D)
        glBindTexture(GL_TEXTURE_2D, texture)
    buffers = [(ctypes.c_float * len(values)).from_buffer(values) for _, _, _, values in arrays]
    for (state, pointer, components, _), buffer in zip(arrays, buffers):
        glEnableClientState(state)
        if components:
            pointer(components, GL_FLOAT, 0, buffer)
        else:
            pointer(GL_FLOAT, 0, buffer)
    glDrawArrays(GL_TRIANGLES, 0, len(batch.positions) // 3)
    for state, *_ in arrays:
        glDisableClientState(state)
    if texture is not None:
        glDisable(GL_TEXTURE_2D)


def _multiply(p: tuple[float, ...], q: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(sum(p[4 * row + k] * q[4 * k + column] for k in range(4)) for row in range(4) for column in range(4))


# -- the unit solids' triangles ----------------------------------------------------------------


def _draw_mesh(mesh: Mesh) -> None:
    glBegin(GL_TRIANGLES)
    for normal, position in mesh:
        glNormal3f(*normal)
        glVertex3f(*position)
    glEnd()


def _quad_triangles(corners: Sequence[tuple[Vec3, Vec3]]) -> Mesh:
    a, b, c, d = corners
    return [a, b, c, a, c, d]


def _cube_mesh() -> Mesh:
    mesh: Mesh = []
    for normal, corners in CUBE_FACES:
        n = (float(normal[0]), float(normal[1]), float(normal[2]))
        mesh += _quad_triangles([(n, corner) for corner in corners])
    return mesh


def _ring(sides: int) -> list[tuple[float, float]]:
    return [(math.cos(2 * math.pi * i / sides), math.sin(2 * math.pi * i / sides)) for i in range(sides + 1)]


def _cylinder_mesh(sides: int) -> Mesh:
    ring, mesh = _ring(sides), []
    for (c0, s0), (c1, s1) in zip(ring, ring[1:]):
        mesh += _quad_triangles([((c0, 0.0, s0), (c0, 1.0, s0)), ((c1, 0.0, s1), (c1, 1.0, s1)), ((c1, 0.0, s1), (c1, 0.0, s1)), ((c0, 0.0, s0), (c0, 0.0, s0))])
        mesh += [((0.0, 1.0, 0.0), (0.0, 1.0, 0.0)), ((0.0, 1.0, 0.0), (c1, 1.0, s1)), ((0.0, 1.0, 0.0), (c0, 1.0, s0))]
        mesh += [((0.0, -1.0, 0.0), (0.0, 0.0, 0.0)), ((0.0, -1.0, 0.0), (c0, 0.0, s0)), ((0.0, -1.0, 0.0), (c1, 0.0, s1))]
    return mesh


def _cone_mesh(sides: int) -> Mesh:
    ring, mesh = _ring(sides), []
    for (c0, s0), (c1, s1) in zip(ring, ring[1:]):
        middle = math.atan2(s0 + s1, c0 + c1)
        mesh += [((math.cos(middle), 1.0, math.sin(middle)), (0.0, 1.0, 0.0)), ((c1, 1.0, s1), (c1, 0.0, s1)), ((c0, 1.0, s0), (c0, 0.0, s0))]
        mesh += [((0.0, -1.0, 0.0), (0.0, 0.0, 0.0)), ((0.0, -1.0, 0.0), (c0, 0.0, s0)), ((0.0, -1.0, 0.0), (c1, 0.0, s1))]
    return mesh


def _sphere_mesh(slices: int, stacks: int) -> Mesh:
    def point(latitude: float, around: float) -> tuple[Vec3, Vec3]:
        p = (math.cos(latitude) * math.cos(around), math.sin(latitude), math.cos(latitude) * math.sin(around))
        return p, p

    mesh: Mesh = []
    for i in range(stacks):
        low, high = (math.pi * (k / stacks - 0.5) for k in (i, i + 1))
        for j in range(slices):
            a0, a1 = (2 * math.pi * k / slices for k in (j, j + 1))
            mesh += _quad_triangles([point(low, a0), point(high, a0), point(high, a1), point(low, a1)])
    return mesh


def _gable_mesh() -> Mesh:
    mesh: Mesh = []
    for side in (-1.0, 1.0):  # the two slopes
        n = (side, 0.5, 0.0)
        mesh += _quad_triangles([(n, (side * 0.5, 0.0, -0.5)), (n, (0.0, 1.0, -0.5)), (n, (0.0, 1.0, 0.5)), (n, (side * 0.5, 0.0, 0.5))])
    down = (0.0, -1.0, 0.0)
    mesh += _quad_triangles([(down, (-0.5, 0.0, -0.5)), (down, (0.5, 0.0, -0.5)), (down, (0.5, 0.0, 0.5)), (down, (-0.5, 0.0, 0.5))])
    for end in (-0.5, 0.5):  # the gable ends
        n = (0.0, 0.0, 2 * end)
        mesh += [(n, (-0.5, 0.0, end)), (n, (0.5, 0.0, end)), (n, (0.0, 1.0, end))]
    return mesh
