"""OpenGL view of the character in a fortress courtyard (fixed-function pipeline).

The robot is drawn by the skeleton's matrix-stack traversal run on OpenGL's own
modelview stack: every joint is glPushMatrix, glTranslate to the joint,
glRotate by its angle, draw its box, recurse, glPopMatrix. The same traversal, run a
second time under a matrix that flattens everything onto the floor along the
light, draws the shadow -- so the feet visibly meet it on the ground and leave
it in a run's flight phases.
"""

from __future__ import annotations

import math
import time
from types import SimpleNamespace

from OpenGL.GL import (
    GL_AMBIENT,
    GL_AMBIENT_AND_DIFFUSE,
    GL_COLOR_BUFFER_BIT,
    GL_COLOR_MATERIAL,
    GL_COMPILE,
    GL_DEPTH_BUFFER_BIT,
    GL_DEPTH_TEST,
    GL_DIFFUSE,
    GL_FRONT_AND_BACK,
    GL_LIGHT0,
    GL_LIGHTING,
    GL_MODELVIEW,
    GL_NORMALIZE,
    GL_POLYGON,
    GL_POSITION,
    GL_PROJECTION,
    GL_QUADS,
    glBegin,
    glCallList,
    glClear,
    glClearColor,
    glColor3f,
    glColorMaterial,
    glDisable,
    glEnable,
    glEnd,
    glEndList,
    glGenLists,
    glLightfv,
    glLoadIdentity,
    glMatrixMode,
    glMultMatrixf,
    glNewList,
    glNormal3f,
    glPopMatrix,
    glPushMatrix,
    glRotatef,
    glScalef,
    glTranslatef,
    glVertex3f,
)
from OpenGL.GLU import gluLookAt, gluPerspective
from PyQt6.QtCore import Qt
from PyQt6.QtOpenGLWidgets import QOpenGLWidget

from .game import COURTYARD, Game
from .hierarchy.animator import Animator
from .hierarchy.mocap import MocapAnimator
from .hierarchy.parts import Face
from .hierarchy.skeleton import Joint, traverse

# skeleton.traverse's stack interface, backed by OpenGL's modelview stack.
GL_MATRIX_STACK = SimpleNamespace(push=glPushMatrix, pop=glPopMatrix, translate=glTranslatef, rotate=glRotatef)

LIGHT = (0.4, 1.0, 0.6)  # direction toward the sun
SKY = (0.62, 0.78, 0.92)
SHADOW = (0.28, 0.3, 0.33)
LEFT_SIDE, RIGHT_SIDE, BODY, VISOR = (0.95, 0.55, 0.15), (0.2, 0.55, 0.95), (0.78, 0.8, 0.84), (0.1, 0.9, 0.9)
CRYSTAL, HIGH_CRYSTAL = (1.0, 0.78, 0.15), (0.35, 0.85, 1.0)
STONE, ROOF, WOOD = (0.74, 0.69, 0.6), (0.62, 0.3, 0.22), (0.42, 0.27, 0.15)
WALL_HEIGHT, WALL_THICKNESS = 1.3, 0.8  # low enough for the camera to see over
TILE = 1.0  # floor checker size (m)
FLOOR_TILES = 40  # tiles across the floor patch kept under the robot

# (normal, corners) of each face of the unit cube centered at the origin.
CUBE_FACES = (
    ((1, 0, 0), ((0.5, -0.5, -0.5), (0.5, 0.5, -0.5), (0.5, 0.5, 0.5), (0.5, -0.5, 0.5))),
    ((-1, 0, 0), ((-0.5, -0.5, 0.5), (-0.5, 0.5, 0.5), (-0.5, 0.5, -0.5), (-0.5, -0.5, -0.5))),
    ((0, 1, 0), ((-0.5, 0.5, -0.5), (-0.5, 0.5, 0.5), (0.5, 0.5, 0.5), (0.5, 0.5, -0.5))),
    ((0, -1, 0), ((-0.5, -0.5, -0.5), (0.5, -0.5, -0.5), (0.5, -0.5, 0.5), (-0.5, -0.5, 0.5))),
    ((0, 0, 1), ((-0.5, -0.5, 0.5), (0.5, -0.5, 0.5), (0.5, 0.5, 0.5), (-0.5, 0.5, 0.5))),
    ((0, 0, -1), ((0.5, -0.5, -0.5), (-0.5, -0.5, -0.5), (-0.5, 0.5, -0.5), (0.5, 0.5, -0.5))),
)


class RobotView(QOpenGLWidget):
    """Draws the robot and the game's crystals on a checkered floor; drag to orbit, wheel to zoom."""

    def __init__(
        self, animator: Animator | MocapAnimator, game: Game, parts: dict[str, list[Face]] | None = None, parent=None
    ) -> None:
        super().__init__(parent)
        self.animator = animator
        self.game = game
        self.parts = parts or {}  # mesh pieces per joint name; joints without any are drawn as boxes
        self._part_lists: dict[str, tuple[int, int]] = {}
        self.yaw, self.pitch, self.distance = 35.0, 12.0, 4.2  # camera orbit around the robot
        self._last_mouse = None
        self._cube = self._floor = self._fortress = 0
        self._shadow_pass = False

    def initializeGL(self) -> None:
        glClearColor(*SKY, 1.0)
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glLightfv(GL_LIGHT0, GL_AMBIENT, (0.35, 0.35, 0.38, 1.0))
        glLightfv(GL_LIGHT0, GL_DIFFUSE, (0.75, 0.75, 0.72, 1.0))
        glEnable(GL_COLOR_MATERIAL)
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
        glEnable(GL_NORMALIZE)  # glScalef stretches the cube's normals
        self._cube = _compile(_draw_unit_cube)
        self._floor = _compile(_draw_floor)
        self._fortress = _compile(_draw_fortress)
        # Each part twice: in its colors, and bare for the shadow, which has a color of its own.
        self._part_lists = {
            joint: (_compile(lambda f=faces: _draw_faces(f, colored=True)), _compile(lambda f=faces: _draw_faces(f, colored=False)))
            for joint, faces in self.parts.items()
        }

    def resizeGL(self, width: int, height: int) -> None:
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        gluPerspective(45.0, width / max(height, 1), 0.1, 200.0)
        glMatrixMode(GL_MODELVIEW)

    def paintGL(self) -> None:
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glLoadIdentity()
        robot = self.animator
        target = (robot.x, 0.9, robot.z)
        yaw, pitch = math.radians(self.yaw), math.radians(self.pitch)
        eye = (
            target[0] + self.distance * math.cos(pitch) * math.sin(yaw),
            target[1] + self.distance * math.sin(pitch),
            target[2] + self.distance * math.cos(pitch) * math.cos(yaw),
        )
        gluLookAt(*eye, *target, 0.0, 1.0, 0.0)
        glLightfv(GL_LIGHT0, GL_POSITION, (*LIGHT, 0.0))  # directional, fixed in the world

        # The floor patch follows the robot in whole checker periods, so it looks endless.
        glPushMatrix()
        glTranslatef(2 * TILE * round(robot.x / (2 * TILE)), 0.0, 2 * TILE * round(robot.z / (2 * TILE)))
        glCallList(self._floor)
        glPopMatrix()
        glCallList(self._fortress)

        glDisable(GL_LIGHTING)
        glPushMatrix()
        glMultMatrixf(_shadow_matrix(LIGHT))
        self._draw_robot(shadow=True)
        glPopMatrix()
        glEnable(GL_LIGHTING)

        self._draw_robot(shadow=False)
        self._draw_crystals()

    def _draw_crystals(self) -> None:
        """Each crystal still out there: a cube on its corner, spinning and bobbing."""
        spin = (time.monotonic() * 90.0) % 360.0
        for index, crystal in enumerate(self.game.crystals):
            if index in self.game.collected:
                continue
            glPushMatrix()
            glTranslatef(crystal.x, crystal.y + 0.08 * math.sin(math.radians(2.0 * spin)), crystal.z)
            glRotatef(spin, 0.0, 1.0, 0.0)
            glRotatef(45.0, 1.0, 0.0, 1.0)
            glScalef(0.28, 0.28, 0.28)
            glColor3f(*(HIGH_CRYSTAL if crystal.high else CRYSTAL))
            glCallList(self._cube)
            glPopMatrix()

    def _draw_robot(self, shadow: bool) -> None:
        self._shadow_pass = shadow
        glPushMatrix()
        self.animator.place(GL_MATRIX_STACK)
        traverse(self.animator.skeleton, self.animator.pose, GL_MATRIX_STACK, self._draw_part)
        glPopMatrix()

    def _draw_part(self, joint: Joint) -> None:
        """Draw a joint's mesh piece, or its box, in the joint's frame, which the traversal has just set up."""
        lists = self._part_lists.get(joint.name)
        if lists:
            if self._shadow_pass:
                glColor3f(*SHADOW)
            glCallList(lists[1] if self._shadow_pass else lists[0])
            return
        if not any(joint.size):
            return
        glPushMatrix()
        glTranslatef(*joint.center)
        glScalef(*joint.size)
        glColor3f(*(SHADOW if self._shadow_pass else _color(joint.name)))
        glCallList(self._cube)
        glPopMatrix()

    def mousePressEvent(self, event) -> None:
        self._last_mouse = event.position()

    def mouseMoveEvent(self, event) -> None:
        if self._last_mouse is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.position() - self._last_mouse
            self.yaw -= delta.x() * 0.4
            self.pitch = max(0.0, min(80.0, self.pitch + delta.y() * 0.4))  # never under the floor
            self.update()
        self._last_mouse = event.position()

    def wheelEvent(self, event) -> None:
        self.distance = max(1.5, min(30.0, self.distance * 0.999 ** event.angleDelta().y()))
        self.update()


def _color(name: str) -> tuple[float, float, float]:
    """Left limbs orange, right limbs blue -- the antiphase reads at a glance."""
    if name.startswith("left_"):
        return LEFT_SIDE
    if name.startswith("right_"):
        return RIGHT_SIDE
    return VISOR if name == "visor" else BODY


def _shadow_matrix(light: tuple[float, float, float]) -> list[float]:
    """Projects points onto the floor along the light (column-major for glMultMatrixf).

    x' = x - y*lx/ly, z' = z - y*lz/ly, y' = a hair above the floor, so the
    shadow does not fight the floor for the same depth.
    """
    lx, ly, lz = light
    return [
        1.0, 0.0, 0.0, 0.0,
        -lx / ly, 0.0, -lz / ly, 0.0,
        0.0, 0.0, 1.0, 0.0,
        0.0, 0.002, 0.0, 1.0,
    ]


def _compile(draw) -> int:
    """Record a drawing into a display list, replayed each frame with glCallList."""
    display_list = glGenLists(1)
    glNewList(display_list, GL_COMPILE)
    draw()
    glEndList()
    return display_list


def _draw_faces(faces: list[Face], colored: bool) -> None:
    for face in faces:
        if colored:
            glColor3f(*face.color)
        glNormal3f(*face.normal)
        glBegin(GL_POLYGON)
        for vertex in face.vertices:
            glVertex3f(*vertex)
        glEnd()


def _draw_unit_cube() -> None:
    glBegin(GL_QUADS)
    for normal, corners in CUBE_FACES:
        glNormal3f(*normal)
        for corner in corners:
            glVertex3f(*corner)
    glEnd()


def _box(center: tuple[float, float, float], size: tuple[float, float, float], color, yaw: float = 0.0) -> None:
    glPushMatrix()
    glTranslatef(*center)
    glRotatef(yaw, 0.0, 1.0, 0.0)
    glScalef(*size)
    glColor3f(*color)
    _draw_unit_cube()
    glPopMatrix()


def _draw_fortress() -> None:
    """The courtyard of a colonial island fortress: walls with merlons, sentry boxes, a gatehouse.

    One wall, with the sentry box on its corner, is modeled once and turned a
    quarter at a time about the vertical -- the matrix stack again.
    """
    face = COURTYARD + WALL_THICKNESS / 2  # the walls' center line
    span = COURTYARD + WALL_THICKNESS
    for side in range(4):
        glPushMatrix()
        glRotatef(90.0 * side, 0.0, 1.0, 0.0)
        _box((0.0, WALL_HEIGHT / 2, face), (2 * span, WALL_HEIGHT, WALL_THICKNESS), STONE)
        for i in range(int(2 * span)):  # a merlon every meter
            _box((-span + 0.5 + i, WALL_HEIGHT + 0.18, face), (0.5, 0.36, WALL_THICKNESS), STONE)
        _box((face, WALL_HEIGHT + 0.8, face), (1.3, 1.6, 1.3), STONE)  # sentry box on the corner
        _box((face, WALL_HEIGHT + 1.85, face), (1.0, 0.5, 1.0), ROOF, yaw=45.0)
        glPopMatrix()
    _box((0.0, 1.4, -face), (3.6, 2.8, 1.6), STONE)  # gatehouse
    _box((0.0, 0.95, -face + 0.85), (1.6, 1.9, 0.1), WOOD)


def _draw_floor() -> None:
    half = FLOOR_TILES // 2
    glBegin(GL_QUADS)
    glNormal3f(0.0, 1.0, 0.0)
    for i in range(-half, half):
        for j in range(-half, half):
            shade = 0.82 if (i + j) % 2 == 0 else 0.68
            glColor3f(shade, shade, shade * 0.95)
            x, z = i * TILE, j * TILE
            for corner_x, corner_z in ((x, z), (x, z + TILE), (x + TILE, z + TILE), (x + TILE, z)):
                glVertex3f(corner_x, 0.0, corner_z)
    glEnd()
