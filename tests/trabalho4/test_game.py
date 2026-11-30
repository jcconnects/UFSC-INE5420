"""Game rules (trabalho 4.0): fish to catch, some only within reach of a jump."""

import pytest
from pytest import approx

from trabalho4.game import COURTYARD, Fish, Game
from trabalho4.fisherman import load_fisherman
from trabalho4.hierarchy.animator import Animator

DT = 1 / 120


def _run(robot, game, seconds):
    for _ in range(round(seconds / DT)):
        robot.update(DT)
        game.update(robot, DT)


def test_walking_into_a_fish_catches_it():
    robot, game = Animator(), Game([Fish(0.0, 0.6, 2.0)])

    robot.steer(0.0)  # straight at it
    _run(robot, game, 3.0)

    assert game.score == 1


def test_a_tuna_up_high_needs_a_jump():
    robot, game = Animator(), Game([Fish(0.0, 2.1, 0.0)])  # right overhead

    _run(robot, game, 1.0)
    assert game.score == 0

    robot.jump()
    _run(robot, game, 1.5)
    assert game.score == 1


def test_the_clock_stops_when_every_fish_is_caught():
    robot, game = Animator(), Game([Fish(0.0, 0.6, 0.0)])

    _run(robot, game, 1.0)

    assert game.won
    assert game.time == approx(DT)  # caught on the first frame, then the clock stopped


def test_the_courtyard_walls_keep_the_robot_in():
    robot, game = Animator(), Game([])

    robot.steer(0.0, run=True)  # straight at the wall
    _run(robot, game, 8.0)

    assert robot.z < COURTYARD


def test_the_motion_captured_fisherman_reaches_a_tuna_only_by_jumping():
    fisherman, _ = load_fisherman()
    game = Game([Fish(0.0, 2.1, 0.0)])

    _run(fisherman, game, 1.0)
    assert game.score == 0

    fisherman.jump()
    _run(fisherman, game, 2.5)
    assert game.score == 1


@pytest.mark.parametrize("make", [Animator, lambda: load_fisherman()[0]], ids=["robot", "fisherman"])
def test_a_jump_on_the_run_catches_a_tuna(make):
    character, game = make(), Game([Fish(0.0, 2.1, 6.0)])

    character.steer(0.0, run=True)  # straight under it
    while character.z < 5.0:  # 1 m short of it
        character.update(DT)
        game.update(character, DT)
    character.jump()
    _run(character, game, 2.5)

    assert game.score == 1
