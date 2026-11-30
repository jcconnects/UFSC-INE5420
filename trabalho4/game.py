"""The game: collect every crystal in the village square, as fast as you can.

Ground crystals float at waist height and are picked up by walking or running
into them; high crystals float above the robot's reach and only a jump gets
the robot to them. The quay and the low stone walls around the square keep the
character in. Pure Python, no Qt or OpenGL: the window draws the village and
the crystals and shows the score.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

COURTYARD = 12.0  # m from the center to the square's edge: the quay on one side, low walls on the others
ROBOT_RADIUS = 0.4  # m the robot keeps from a wall
PICKUP_RADIUS = 0.6  # m, between the robot's center line and a crystal
FEET_BELOW_PELVIS = 1.0  # m, the robot's vertical reach relative to its pelvis
HEAD_ABOVE_PELVIS = 0.9


@dataclass(frozen=True)
class Crystal:
    x: float
    y: float
    z: float

    @property
    def high(self) -> bool:
        return self.y > 1.5


def crystal_field() -> list[Crystal]:
    """Eight crystals on a ring at waist height and four high ones farther out."""
    ground = [Crystal(4.0 * math.sin(a), 0.6, 4.0 * math.cos(a)) for a in (i * math.pi / 4 for i in range(8))]
    high = [Crystal(7.0 * math.sin(a), 2.1, 7.0 * math.cos(a)) for a in (math.pi / 4 + i * math.pi / 2 for i in range(4))]
    return ground + high


class Game:
    """Which crystals are collected, and the clock that runs until all of them are."""

    def __init__(self, crystals: list[Crystal] | None = None) -> None:
        self.crystals = crystal_field() if crystals is None else crystals
        self.collected: set[int] = set()
        self.time = 0.0

    @property
    def score(self) -> int:
        return len(self.collected)

    @property
    def won(self) -> bool:
        return self.score == len(self.crystals)

    def update(self, robot, dt: float) -> None:
        """Keep the robot inside the walls, pick up every crystal it touches, and run the clock."""
        limit = COURTYARD - ROBOT_RADIUS
        robot.x = max(-limit, min(limit, robot.x))
        robot.z = max(-limit, min(limit, robot.z))
        if self.won:
            return
        self.time += dt
        for index, crystal in enumerate(self.crystals):
            close = math.hypot(crystal.x - robot.x, crystal.z - robot.z) < PICKUP_RADIUS
            within_reach = robot.height - FEET_BELOW_PELVIS <= crystal.y <= robot.height + HEAD_ABOVE_PELVIS
            if close and within_reach:
                self.collected.add(index)
