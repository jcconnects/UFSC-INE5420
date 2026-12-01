"""OpenGL view of the character in an Azorean fishing village (fixed-function pipeline).

The character is drawn by the skeleton's matrix-stack traversal run on OpenGL's
own modelview stack: every joint is glPushMatrix, glTranslate to the joint,
glRotate by its angle, draw its part, recurse, glPopMatrix. The same traversal,
run a second time under a matrix that flattens everything onto the ground along
the light, draws its shadow -- and the village's houses and walls cast theirs
the same way. The shadows are blended, and the stencil buffer keeps them on the
land (never over the sea) and darkens each spot only once where two overlap.
"""

from __future__ import annotations

import math
import time
from functools import partial
from types import SimpleNamespace

from OpenGL.GL import (
    GL_ALWAYS,
    GL_AMBIENT,
    GL_AMBIENT_AND_DIFFUSE,
    GL_BLEND,
    GL_COLOR_BUFFER_BIT,
    GL_COLOR_MATERIAL,
    GL_DEPTH_BUFFER_BIT,
    GL_DEPTH_TEST,
    GL_DIFFUSE,
    GL_EQUAL,
    GL_FOG,
    GL_FOG_COLOR,
    GL_FOG_END,
    GL_FOG_MODE,
    GL_FOG_START,
    GL_FRONT_AND_BACK,
    GL_INCR,
    GL_KEEP,
    GL_LIGHT0,
    GL_LIGHTING,
    GL_LINEAR,
    GL_MODELVIEW,
    GL_NORMALIZE,
    GL_ONE_MINUS_SRC_ALPHA,
    GL_POLYGON,
    GL_POSITION,
    GL_PROJECTION,
    GL_REPLACE,
    GL_SRC_ALPHA,
    GL_STENCIL_BUFFER_BIT,
    GL_STENCIL_TEST,
    glBegin,
    glBlendFunc,
    glCallList,
    glClear,
    glClearColor,
    glColor3f,
    glColor4f,
    glColorMaterial,
    glDepthMask,
    glDisable,
    glEnable,
    glEnd,
    glFogf,
    glFogfv,
    glFogi,
    glLightfv,
    glLoadIdentity,
    glMatrixMode,
    glMultMatrixf,
    glNormal3f,
    glPopMatrix,
    glPushMatrix,
    glRotatef,
    glScalef,
    glStencilFunc,
    glStencilOp,
    glTexCoord2f,
    glTranslatef,
    glVertex3f,
)
from OpenGL.GLU import gluLookAt, gluPerspective
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage
from PyQt6.QtOpenGLWidgets import QOpenGLWidget

from .fish_models import FishModels
from .game import Game
from .gl_shapes import compile_list, textured, upload_texture
from .hierarchy.animator import Animator
from .hierarchy.mocap import MocapAnimator
from .hierarchy.parts import Face
from .hierarchy.skeleton import Joint, traverse
from .scenery import HORIZON, Harbor

# skeleton.traverse's stack interface, backed by OpenGL's modelview stack.
GL_MATRIX_STACK = SimpleNamespace(push=glPushMatrix, pop=glPopMatrix, translate=glTranslatef, rotate=glRotatef)

LIGHT = (0.5, 1.0, -0.45)  # direction toward the sun: high, over the sea and to the east
SHADOW, SHADOW_ALPHA = (0.04, 0.06, 0.12), 0.42  # a bluish dark, blended over the ground
FOG_START, FOG_END = 60.0, 1250.0  # m: the haze that fades the far hills, the sea and Pico into the sky
LEFT_SIDE, RIGHT_SIDE, BODY, VISOR = (0.95, 0.55, 0.15), (0.2, 0.55, 0.95), (0.78, 0.8, 0.84), (0.1, 0.9, 0.9)


class RobotView(QOpenGLWidget):
    """Draws the character, the game's fish and the village around them; drag to orbit, wheel to zoom."""

    def __init__(
        self, animator: Animator | MocapAnimator, game: Game, parts: dict[str, list[Face]] | None = None, parent=None
    ) -> None:
        super().__init__(parent)
        self.animator = animator
        self.game = game
        self.parts = parts or {}  # mesh pieces per joint name; joints without any are drawn as boxes
        self._part_lists: dict[str, tuple[int, int, int]] = {}
        self.ai_textures = True  # off: the fisherman in the model's flat colors, without the AI-made textures
        self.yaw, self.pitch, self.distance = 35.0, 12.0, 4.2  # camera orbit around the character
        self._last_mouse = None
        self.harbor = Harbor()
        self.fish = FishModels()
        self._start = time.monotonic()
        self._shadow_pass = False

    def initializeGL(self) -> None:
        glClearColor(*HORIZON, 1.0)
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_LIGHTING)
        glEnable(GL_LIGHT0)
        glLightfv(GL_LIGHT0, GL_AMBIENT, (0.38, 0.39, 0.42, 1.0))
        glLightfv(GL_LIGHT0, GL_DIFFUSE, (0.75, 0.74, 0.7, 1.0))
        glEnable(GL_COLOR_MATERIAL)
        glColorMaterial(GL_FRONT_AND_BACK, GL_AMBIENT_AND_DIFFUSE)
        glEnable(GL_NORMALIZE)  # glScalef stretches the solids' normals
        glEnable(GL_FOG)
        glFogi(GL_FOG_MODE, GL_LINEAR)
        glFogfv(GL_FOG_COLOR, (*HORIZON, 1.0))
        glFogf(GL_FOG_START, FOG_START)
        glFogf(GL_FOG_END, FOG_END)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)
        self.harbor.initialize()
        assert self.harbor.solids is not None
        self.fish.initialize(self.harbor.solids)
        # Each texture image uploaded once. Each part three times: in its colors and textures, bare for
        # the shadow (which has a color of its own), and in its colors alone, for when the textures are off.
        paths = {face.texture for faces in self.parts.values() for face in faces if face.texture}
        textures = {path: upload_texture(_image(path)) for path in paths}
        self._part_lists = {
            joint: (
                compile_list(partial(_draw_faces, faces, colored=True, textures=textures)),
                compile_list(partial(_draw_faces, faces, colored=False, textures=textures)),
                compile_list(partial(_draw_faces, faces, colored=True, textures={})),
            )
            for joint, faces in self.parts.items()
        }

    def resizeGL(self, width: int, height: int) -> None:
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        gluPerspective(45.0, width / max(height, 1), 0.15, 3000.0)
        glMatrixMode(GL_MODELVIEW)

    def paintGL(self) -> None:
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT | GL_STENCIL_BUFFER_BIT)
        glLoadIdentity()
        character = self.animator
        target = (character.x, 0.9, character.z)
        yaw, pitch = math.radians(self.yaw), math.radians(self.pitch)
        eye = (
            target[0] + self.distance * math.cos(pitch) * math.sin(yaw),
            target[1] + self.distance * math.sin(pitch),
            target[2] + self.distance * math.cos(pitch) * math.cos(yaw),
        )
        gluLookAt(*eye, *target, 0.0, 1.0, 0.0)
        seconds = time.monotonic() - self._start
        self.harbor.draw_sky(eye)
        glLightfv(GL_LIGHT0, GL_POSITION, (*LIGHT, 0.0))  # directional, fixed in the world

        # The land marks the stencil: shadows fall only there, and darken each spot once.
        glEnable(GL_STENCIL_TEST)
        glStencilFunc(GL_ALWAYS, 1, 0xFF)
        glStencilOp(GL_KEEP, GL_KEEP, GL_REPLACE)
        self.harbor.draw_ground()
        glStencilFunc(GL_EQUAL, 1, 0xFF)
        glStencilOp(GL_KEEP, GL_KEEP, GL_INCR)
        glDisable(GL_LIGHTING)
        glEnable(GL_BLEND)
        glDepthMask(False)
        glColor4f(*SHADOW, SHADOW_ALPHA)
        glPushMatrix()
        glMultMatrixf(_shadow_matrix(LIGHT))
        self.harbor.draw_shadow_casters()
        self._draw_character(shadow=True)
        self.fish.draw(self.game, seconds, shadow=True)
        glPopMatrix()
        glDepthMask(True)
        glDisable(GL_BLEND)
        glEnable(GL_LIGHTING)
        glDisable(GL_STENCIL_TEST)

        self.harbor.draw_scenery(seconds)
        self._draw_character(shadow=False)
        self.fish.draw(self.game, seconds)

    def _draw_character(self, shadow: bool) -> None:
        self._shadow_pass = shadow
        glPushMatrix()
        self.animator.place(GL_MATRIX_STACK)
        traverse(self.animator.skeleton, self.animator.pose, GL_MATRIX_STACK, self._draw_part)
        glPopMatrix()

    def _draw_part(self, joint: Joint) -> None:
        """Draw a joint's mesh piece, or its box, in the joint's frame, which the traversal has just set up."""
        lists = self._part_lists.get(joint.name)
        if lists:
            with_textures, shadow, flat = lists
            glCallList(shadow if self._shadow_pass else with_textures if self.ai_textures else flat)
            return
        if not any(joint.size) or self.harbor.solids is None:
            return
        glPushMatrix()
        glTranslatef(*joint.center)
        glScalef(*joint.size)
        if not self._shadow_pass:  # the shadow pass has set its own color
            glColor3f(*_color(joint.name))
        glCallList(self.harbor.solids.cube)
        glPopMatrix()

    def mousePressEvent(self, event) -> None:
        self._last_mouse = event.position()

    def mouseMoveEvent(self, event) -> None:
        if self._last_mouse is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.position() - self._last_mouse
            self.yaw -= delta.x() * 0.4
            self.pitch = max(0.0, min(80.0, self.pitch + delta.y() * 0.4))  # never under the ground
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
    """Projects points onto the ground along the light (column-major for glMultMatrixf).

    x' = x - y*lx/ly, z' = z - y*lz/ly, y' = a little above the ground, so the
    shadow does not fight the ground for the same depth.
    """
    lx, ly, lz = light
    return [
        1.0, 0.0, 0.0, 0.0,
        -lx / ly, 0.0, -lz / ly, 0.0,
        0.0, 0.0, 1.0, 0.0,
        0.0, 0.01, 0.0, 1.0,
    ]


def _draw_faces(faces: list[Face], colored: bool, textures: dict[str, int]) -> None:
    """A part's faces in their colors, a textured face under its image; or bare, for the shadow."""
    for face in faces:
        texture = textures.get(face.texture) if colored and face.texture else None
        if texture is None:
            if colored:
                glColor3f(*face.color)
            _polygon(face)
        else:
            with textured(texture):  # the image modulates the lit white surface (GL_MODULATE)
                _polygon(face)


def _polygon(face: Face) -> None:
    glNormal3f(*face.normal)
    glBegin(GL_POLYGON)
    for index, vertex in enumerate(face.vertices):
        if face.uvs:
            glTexCoord2f(*face.uvs[index])
        glVertex3f(*vertex)
    glEnd()


def _image(path: str) -> QImage:
    image = QImage(path)
    if image.isNull():
        raise FileNotFoundError(f"texture image missing or unreadable: {path}")
    return image
