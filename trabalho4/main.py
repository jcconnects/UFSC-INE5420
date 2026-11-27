"""Trabalho 4.0: a biped robot walking and running, as a hierarchical model.

Run from the repository root:

    uv run python -m trabalho4.main

Keys: 1 walk, 2 run, 0 stop, Left/Right turn. Drag to orbit the camera, wheel to zoom.
"""

from __future__ import annotations

import sys

from PyQt6.QtCore import QElapsedTimer, Qt, QTimer
from PyQt6.QtGui import QSurfaceFormat
from PyQt6.QtWidgets import QApplication, QMainWindow

from .gl_view import RobotView
from .hierarchy.animator import Animator
from .hierarchy.gaits import IDLE, RUN, WALK
from .hierarchy.skeleton import build_biped

GAIT_KEYS = {Qt.Key.Key_1: WALK, Qt.Key.Key_2: RUN, Qt.Key.Key_0: IDLE}
TURN_STEP = 5.0  # degrees per key press; holding the key repeats it
MAX_FRAME_TIME = 0.05  # seconds; a stalled frame must not fling the robot forward
HELP = "[1] walk  [2] run  [0] stop  [Left/Right] turn  [drag] orbit  [wheel] zoom"


class MainWindow(QMainWindow):
    """The robot view, the animation clock and the keyboard controls."""

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Trabalho 4.0 - Biped robot (hierarchical model)")
        self.animator = Animator(build_biped())
        self.view = RobotView(self.animator)
        self.setCentralWidget(self.view)
        self.resize(1100, 750)
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)  # ~60 fps

    def _tick(self) -> None:
        self.animator.update(min(self._clock.restart() / 1000.0, MAX_FRAME_TIME))
        self.view.update()
        self.statusBar().showMessage(f"{self.animator.gait.name}  {self.animator.speed:4.1f} m/s     {HELP}")

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in GAIT_KEYS:
            self.animator.set_gait(GAIT_KEYS[key])
        elif key == Qt.Key.Key_Left:
            self.animator.turn(TURN_STEP)
        elif key == Qt.Key.Key_Right:
            self.animator.turn(-TURN_STEP)
        else:
            super().keyPressEvent(event)


def main() -> None:
    surface = QSurfaceFormat()
    surface.setDepthBufferSize(24)
    surface.setSamples(4)  # antialiasing
    QSurfaceFormat.setDefaultFormat(surface)
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
