"""The game's fish, swimming in the air of the square: douradas at waist height, tunas up high.

Each is a hierarchical model like everything else in the village: a body with
its eyes and fins, and a tail hung on the body's back end that swings from side
to side as the fish swims. Body and tail are baked into display lists once --
in color, and bare for the shadow -- and each frame only moves them: around a
small circle, bobbing, the body wiggling and the tail swinging further.
"""

from __future__ import annotations

import math
from functools import partial

from OpenGL.GL import glCallList

from .game import Game
from .gl_shapes import Color, Solids, bake, bare, compile_list, place, pop, push, rotate, translate

GOLD, PALE_GOLD, BROW = (1.0, 0.76, 0.2), (1.0, 0.92, 0.62), (1.0, 0.88, 0.1)
TUNA_BACK, TUNA_BELLY, FINLET = (0.1, 0.18, 0.42), (0.84, 0.87, 0.92), (0.98, 0.84, 0.12)
EYE = (0.05, 0.05, 0.06)
SWIM_RADIUS = 0.25  # m: each fish circles its spot, well inside the catching distance


class FishModels:
    """Douradas and tunas: display lists made once, placed every frame."""

    def __init__(self) -> None:
        self._colored: dict[bool, tuple[int, int]] = {}  # high -> (body, tail)
        self._bare: dict[bool, tuple[int, int]] = {}

    def initialize(self, solids: Solids) -> None:
        for high, body, tail in ((False, _dourada_body, _dourada_tail), (True, _tuna_body, _tuna_tail)):
            self._colored[high] = _bake_pair(body, tail, solids)
            with bare():
                self._bare[high] = _bake_pair(body, tail, solids)

    def draw(self, game: Game, seconds: float, shadow: bool = False) -> None:
        """Every fish not caught yet, swimming in place; `shadow` draws them bare, for the shadow pass."""
        lists = self._bare if shadow else self._colored
        for index, fish in enumerate(game.fish):
            if index in game.collected or fish.high not in lists:
                continue
            body, tail = lists[fish.high]
            phase = 1.7 * index
            beat = (6.0 if fish.high else 8.0) * seconds + phase  # tunas beat their tails slower
            angle = 0.8 * seconds + phase
            push()
            translate(fish.x + SWIM_RADIUS * math.cos(angle), fish.y + 0.06 * math.sin(1.7 * seconds + phase), fish.z + SWIM_RADIUS * math.sin(angle))
            rotate(-math.degrees(angle), 0.0, 1.0, 0.0)  # nose along the circle
            rotate(6.0 * math.sin(beat - 1.0), 0.0, 1.0, 0.0)  # the body wiggles
            glCallList(body)
            translate(0.0, 0.0, -(0.42 if fish.high else 0.22))  # the tail's hinge, at the body's back end
            rotate((18.0 if fish.high else 25.0) * math.sin(beat), 0.0, 1.0, 0.0)
            glCallList(tail)
            pop()


def _bake_pair(body, tail, solids: Solids) -> tuple[int, int]:
    return compile_list(partial(bake, partial(body, solids))), compile_list(partial(bake, partial(tail, solids)))


def _fin(s: Solids, at: tuple[float, float, float], length: float, height: float, color: Color) -> None:
    """A thin triangular fin standing on the back (or hanging under the belly, with a negative height)."""
    place(s.gable, at, (length, abs(height), 0.012), color, turn=90.0, roll=180.0 if height < 0 else 0.0)


def _dourada_body(s: Solids) -> None:
    """A gilthead bream: deep, flat-sided, silvery gold, with the gold band between the eyes it is named for."""
    place(s.sphere, (0.0, 0.0, 0.0), (0.07, 0.15, 0.24), GOLD)
    place(s.sphere, (0.0, -0.05, 0.01), (0.066, 0.1, 0.2), PALE_GOLD)
    place(s.cube, (0.0, 0.075, 0.17), (0.11, 0.025, 0.05), BROW, tilt=-25.0)
    for side in (-1.0, 1.0):
        place(s.ball, (side * 0.05, 0.035, 0.16), (0.022, 0.022, 0.022), EYE)
        place(s.cube, (side * 0.07, -0.03, 0.06), (0.06, 0.008, 0.05), GOLD, turn=side * 30.0, roll=side * 20.0)  # pectoral fins
    _fin(s, (0.0, 0.12, -0.01), 0.26, 0.09, GOLD)
    _fin(s, (0.0, -0.11, -0.06), 0.12, -0.05, GOLD)


def _dourada_tail(s: Solids) -> None:
    place(s.cube, (0.0, 0.0, -0.02), (0.035, 0.06, 0.06), GOLD)
    for side in (-1.0, 1.0):  # a forked tail
        place(s.cube, (0.0, side * 0.05, -0.08), (0.012, 0.05, 0.14), GOLD, tilt=side * 35.0)


def _tuna_body(s: Solids) -> None:
    """A tuna: a dark blue torpedo with a silver belly, a row of yellow finlets, long pectoral fins."""
    place(s.sphere, (0.0, 0.0, 0.0), (0.13, 0.14, 0.42), TUNA_BACK)
    place(s.sphere, (0.0, -0.04, 0.0), (0.122, 0.11, 0.39), TUNA_BELLY)
    for side in (-1.0, 1.0):
        place(s.ball, (side * 0.09, 0.03, 0.3), (0.025, 0.025, 0.025), EYE)
        place(s.cube, (side * 0.15, -0.01, 0.08), (0.14, 0.008, 0.05), TUNA_BACK, turn=-side * 35.0, roll=side * 15.0)
    _fin(s, (0.0, 0.12, 0.08), 0.2, 0.1, TUNA_BACK)
    _fin(s, (0.0, 0.11, -0.13), 0.12, 0.1, FINLET)
    _fin(s, (0.0, -0.11, -0.13), 0.12, -0.09, FINLET)
    for i in range(5):  # finlets toward the tail, above and below
        z = -0.22 - 0.035 * i
        for y in (0.07 - 0.008 * i, -0.06 + 0.008 * i):
            place(s.cube, (0.0, y, z), (0.01, 0.025, 0.022), FINLET)


def _tuna_tail(s: Solids) -> None:
    place(s.cube, (0.0, 0.0, -0.02), (0.06, 0.05, 0.08), TUNA_BACK)
    for side in (-1.0, 1.0):  # the crescent
        place(s.cube, (0.0, side * 0.09, -0.08), (0.014, 0.04, 0.22), TUNA_BACK, tilt=side * 55.0)
