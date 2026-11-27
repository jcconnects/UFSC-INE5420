"""Animator (trabalho 4.0): the biped moving through the world on its gaits."""

import pytest
from pytest import approx

from trabalho4.hierarchy.animator import Animator
from trabalho4.hierarchy.gaits import IDLE, RUN, WALK
from trabalho4.hierarchy.skeleton import build_biped

DT = 1 / 120


def _contact(foot):
    """The point of a foot (heel or toe) touching the ground: the lowest one."""
    return min(foot, key=lambda point: point[1])


@pytest.mark.parametrize("gait", [WALK, RUN], ids=lambda gait: gait.name)
def test_the_supporting_foot_stays_planted_on_the_ground(gait):
    robot = Animator(build_biped(), gait)

    planted_frames = 0
    for _ in range(round(2.0 / DT)):
        leg = robot.gait.support_leg(robot.phase)
        before = robot.sole_points()
        robot.update(DT)
        if leg and robot.gait.support_leg(robot.phase) == leg:
            after = robot.sole_points()[leg]
            contact = after.index(_contact(after))
            x, _, z = before[leg][contact]
            assert (after[contact][0], after[contact][2]) == approx((x, z), abs=1e-9)  # no sliding
            assert after[contact][1] == approx(0.0, abs=1e-3)  # and on the ground
            planted_frames += 1

    assert planted_frames > 60


def _strided(gait, strides=1, dt=DT):
    """A robot settled into the gait, then the frames of the next strides."""
    robot = Animator(build_biped(), gait)
    for _ in range(round(gait.period / dt)):
        robot.update(dt)
    for _ in range(round(strides * gait.period / dt)):
        robot.update(dt)
        yield robot


@pytest.mark.parametrize(("gait", "slowest", "fastest"), [(WALK, 1.0, 1.8), (RUN, 2.5, 4.5)], ids=["walk", "run"])
def test_each_gait_keeps_a_steady_pace(gait, slowest, fastest):
    speeds = [robot.speed for robot in _strided(gait)]
    mean = sum(speeds) / len(speeds)

    assert slowest < mean < fastest  # m/s
    assert min(speeds) > 0.85 * mean and max(speeds) < 1.15 * mean


def test_both_feet_are_down_while_the_walk_hands_the_body_over():
    for robot in _strided(WALK):
        if robot.gait.support_leg(robot.phase) and all(
            leg_phase < WALK.duty_factor for leg_phase in (robot.phase % 1, (robot.phase + 0.5) % 1)
        ):
            soles = robot.sole_points()
            assert [_contact(soles[side])[1] for side in ("left", "right")] == approx([0.0, 0.0], abs=0.002)


def _largest_steps_through_a_switch(before, after, dt):
    """Largest one-frame change of any joint angle and of the pelvis height, around a gait switch."""
    robot = Animator(build_biped(), before)
    for _ in range(round(0.4 * before.period / dt)):  # mid-stride: a run is in flight here
        robot.update(dt)
    robot.set_gait(after)
    angle_step = height_step = 0.0
    for _ in range(round(1.0 / dt)):
        pose, height = robot.pose, robot.height
        robot.update(dt)
        angle_step = max(angle_step, *(abs(robot.pose[joint] - angle) for joint, angle in pose.items()))
        height_step = max(height_step, abs(robot.height - height))
    return angle_step, height_step


@pytest.mark.parametrize(
    ("before", "after"), [(WALK, RUN), (RUN, WALK), (RUN, IDLE)], ids=["walk-run", "run-walk", "run-stop"]
)
def test_switching_gaits_blends_into_the_new_motion_without_snapping(before, after):
    # A snap is the same jump at any frame rate; smooth motion takes smaller steps at a higher one.
    coarse = _largest_steps_through_a_switch(before, after, dt=1 / 60)
    fine = _largest_steps_through_a_switch(before, after, dt=1 / 240)

    assert fine[0] < coarse[0] / 2  # joint angles
    assert fine[1] < coarse[1] / 2  # pelvis height


def test_a_quarter_turn_left_walks_off_toward_the_robots_left():
    robot = Animator(build_biped(), WALK)

    robot.turn(90)
    for _ in range(round(1.0 / DT)):
        robot.update(DT)

    assert robot.x > 0.8  # the robot started facing +z, so its left is +x
    assert robot.z == approx(0.0, abs=1e-9)


def test_stopping_brings_the_robot_to_rest():
    robot = Animator(build_biped(), WALK)
    for _ in range(round(1.0 / DT)):
        robot.update(DT)

    robot.set_gait(IDLE)
    for _ in range(round(1.0 / DT)):
        robot.update(DT)
    resting = (robot.x, robot.z, robot.height, robot.pose)
    for _ in range(round(1.0 / DT)):
        robot.update(DT)

    assert (robot.x, robot.z, robot.height) == approx(resting[:3])
    assert robot.pose == approx(resting[3])


def _lowest_foot_point(gait, strides):
    """Height of the lowest point of the feet, frame by frame."""
    return [min(point[1] for foot in robot.sole_points().values() for point in foot) for robot in _strided(gait, strides)]


def test_walking_always_keeps_a_foot_on_the_ground():
    heights = _lowest_foot_point(WALK, strides=2)

    assert heights == approx([0.0] * len(heights), abs=1e-9)


def test_running_takes_flight_and_lands_without_sinking_into_the_ground():
    heights = _lowest_foot_point(RUN, strides=2)

    assert min(heights) >= -1e-9
    assert max(heights) > 0.01  # both feet clearly off the ground
    airborne = sum(height > 1e-6 for height in heights) / len(heights)
    assert airborne == approx(1 - 2 * RUN.duty_factor, abs=0.05)  # two flights per stride
