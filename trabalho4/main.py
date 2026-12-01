"""Trabalho 4.0: a biped walking, running and jumping, as a hierarchical model.

Two characters: a fisherman modeled in Blender and moved by the class's motion
captures, and the procedural robot; C switches between them. T turns the
fisherman's AI-made textures off and on (his flat colors, before the AI, and after).

Run from the repository root:

    uv run python -m trabalho4.main

Hold W/A/S/D or the arrows to walk that way on the screen (hold Shift to run);
let go to stop. Space jumps. Catch every fish -- the tunas up high need a
jump -- against the clock; R starts a new round. Drag to orbit the camera,
wheel to zoom.
"""

from __future__ import annotations

import math
import sys

from PyQt6.QtCore import QElapsedTimer, Qt, QTimer
from PyQt6.QtGui import QSurfaceFormat
from PyQt6.QtWidgets import QApplication, QMainWindow

from .game import Game
from .gl_view import RobotView
from .fisherman import load_fisherman
from .hierarchy.animator import Animator
from .hierarchy.mocap import MocapAnimator

# Direction keys, as (forward, right) on the screen: forward runs into it.
MOVE_KEYS = {
    Qt.Key.Key_W: (1, 0), Qt.Key.Key_Up: (1, 0),
    Qt.Key.Key_S: (-1, 0), Qt.Key.Key_Down: (-1, 0),
    Qt.Key.Key_A: (0, -1), Qt.Key.Key_Left: (0, -1),
    Qt.Key.Key_D: (0, 1), Qt.Key.Key_Right: (0, 1),
}
MAX_FRAME_TIME = 0.05  # seconds; a stalled frame must not fling the robot forward
HELP = (
    "[W A S D / arrows] walk  [+Shift] run  [Space] jump  [C] fisherman/robot  [T] AI textures  [R] new round"
    "  [drag] orbit  [wheel] zoom"
)


class MainWindow(QMainWindow):
    """The robot view, the animation clock and the keyboard controls."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Trabalho 4.0 - Azorean fisherman and biped robot (hierarchical models)")
        self.robot = Animator()
        self.fisherman, parts = load_fisherman()
        self.animator: Animator | MocapAnimator = self.fisherman
        self.game = Game()
        self.view = RobotView(self.animator, self.game, parts)
        self.setCentralWidget(self.view)
        self.resize(1100, 750)
        self._held: set[int] = set()  # keys down right now
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)  # ~60 fps

    def _tick(self) -> None:
        if not self.isActiveWindow():
            self._held.clear()  # keys let go while the window was away never report it
        self._steer()
        dt = min(self._clock.restart() / 1000.0, MAX_FRAME_TIME)
        self.animator.update(dt)
        self.game.update(self.animator, dt)
        self.view.update()
        game = self.game
        score = f"fish {game.score}/{len(game.fish)}  {game.time:5.1f} s"
        if game.won:
            score += "  ALL COLLECTED!"
        looks = "AI textures" if self.view.ai_textures else "flat colors"
        who = f"fisherman (mocap, {looks})" if self.animator is self.fisherman else "robot (procedural)"
        self.statusBar().showMessage(f"{score}     {who}: {self.animator.gait.name} {self.animator.speed:4.1f} m/s     {HELP}")

    def _steer(self) -> None:
        """Point the robot where the held direction keys say, relative to the camera; none held stops it."""
        forward = sum(MOVE_KEYS[key][0] for key in self._held if key in MOVE_KEYS)
        right = sum(MOVE_KEYS[key][1] for key in self._held if key in MOVE_KEYS)
        if forward == 0 and right == 0:
            self.animator.steer(None)
            return
        # The camera looks along heading yaw + 180; screen-right is a quarter turn clockwise of that.
        heading = self.view.yaw + 180.0 - math.degrees(math.atan2(right, forward))
        self.animator.steer(heading % 360.0, run=Qt.Key.Key_Shift in self._held)

    def keyPressEvent(self, event) -> None:
        if event.isAutoRepeat():
            return
        if event.key() == Qt.Key.Key_Space:
            self.animator.jump()
        elif event.key() == Qt.Key.Key_C:
            other = self.robot if self.animator is self.fisherman else self.fisherman
            other.x, other.z, other.heading = self.animator.x, self.animator.z, self.animator.heading
            self.animator = self.view.animator = other
        elif event.key() == Qt.Key.Key_T:
            self.view.ai_textures = not self.view.ai_textures
        elif event.key() == Qt.Key.Key_R:
            self.game = self.view.game = Game()
        self._held.add(event.key())

    def keyReleaseEvent(self, event) -> None:
        if not event.isAutoRepeat():
            self._held.discard(event.key())


def main() -> None:
    surface = QSurfaceFormat()
    surface.setDepthBufferSize(24)
    surface.setStencilBufferSize(8)  # keeps the shadows on the land
    surface.setSamples(4)  # antialiasing
    QSurfaceFormat.setDefaultFormat(surface)
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
