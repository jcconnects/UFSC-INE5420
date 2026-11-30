"""The game: catch every fish in the village square, as fast as you can.

Douradas swim at waist height and are caught by walking or running into them;
tunas swim above the character's reach, and only a jump gets it to them. The
quay and the low stone walls around the square keep the character in. Pure
Python, no Qt or OpenGL: the window draws the village and the fish and shows
the score.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

COURTYARD = 12.0  # m from the center to the square's edge: the quay on one side, low walls on the others
ROBOT_RADIUS = 0.4  # m the robot keeps from a wall
PICKUP_RADIUS = 0.6  # m, between the character's center line and a fish
FEET_BELOW_PELVIS = 1.0  # m, the robot's vertical reach relative to its pelvis
HEAD_ABOVE_PELVIS = 0.9


@dataclass(frozen=True)
class Fish:
    x: float
    y: float
    z: float

    @property
    def high(self) -> bool:
        return self.y > 1.5


def fish_field() -> list[Fish]:
    """Eight douradas on a ring at waist height, and four tunas up high, farther out."""
    ground = [Fish(4.0 * math.sin(a), 0.6, 4.0 * math.cos(a)) for a in (i * math.pi / 4 for i in range(8))]
    high = [Fish(7.0 * math.sin(a), 2.1, 7.0 * math.cos(a)) for a in (math.pi / 4 + i * math.pi / 2 for i in range(4))]
    return ground + high


class Game:
    """Which fish are caught, and the clock that runs until all of them are."""

    def __init__(self, fish: list[Fish] | None = None) -> None:
        self.fish = fish_field() if fish is None else fish
        self.collected: set[int] = set()
        self.time = 0.0

    @property
    def score(self) -> int:
        return len(self.collected)

    @property
    def won(self) -> bool:
        return self.score == len(self.fish)

    def update(self, robot, dt: float) -> None:
        """Keep the character inside the walls, catch every fish it touches, and run the clock."""
        limit = COURTYARD - ROBOT_RADIUS
        robot.x = max(-limit, min(limit, robot.x))
        robot.z = max(-limit, min(limit, robot.z))
        if self.won:
            return
        self.time += dt
        for index, fish in enumerate(self.fish):
            close = math.hypot(fish.x - robot.x, fish.z - robot.z) < PICKUP_RADIUS
            within_reach = robot.height - FEET_BELOW_PELVIS <= fish.y <= robot.height + HEAD_ABOVE_PELVIS
            if close and within_reach:
                self.collected.add(index)
