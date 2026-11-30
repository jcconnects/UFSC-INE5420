"""Animator (trabalho 4.0): the biped moving through the world on its gaits."""

import math

import pytest
from pytest import approx

from trabalho4.hierarchy.animator import TURN_RATE, Animator
from trabalho4.hierarchy.gaits import IDLE, JUMP, RUN, WALK

DT = 1 / 120


def _contact(foot):
    """The point of a foot (heel or toe) touching the ground: the lowest one."""
    return min(foot, key=lambda point: point[1])


@pytest.mark.parametrize("gait", [WALK, RUN], ids=lambda gait: gait.name)
def test_the_supporting_foot_stays_planted_on_the_ground(gait):
    robot = Animator(gait)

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
    robot = Animator(gait)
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
        if all(leg_phase < WALK.duty_factor for leg_phase in WALK.leg_phases(robot.phase).values()):
            soles = robot.sole_points()
            assert [_contact(soles[side])[1] for side in ("left", "right")] == approx([0.0, 0.0], abs=0.002)


def _largest_steps_through_a_switch(before, after, dt):
    """Largest one-frame change of any joint angle and of the pelvis height, around a gait switch."""
    robot = Animator(before)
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


@pytest.mark.parametrize(
    ("before", "after"), [(IDLE, WALK), (WALK, RUN), (WALK, IDLE), (RUN, IDLE)], ids=["start", "walk-run", "stop", "run-stop"]
)
def test_a_foot_resting_on_the_ground_never_slides_through_a_gait_switch(before, after):
    robot = Animator(before)
    for _ in range(round(0.4 * before.period / DT)):
        robot.update(DT)

    robot.set_gait(after)

    assert _slide_on_the_ground(robot, 1.0) < 0.01  # m, over the whole switch


def test_a_quarter_turn_left_walks_off_toward_the_robots_left():
    robot = Animator(WALK)

    robot.turn(90)
    start_x, start_z = robot.x, robot.z
    for _ in range(round(1.0 / DT)):
        robot.update(DT)

    assert robot.x - start_x > 0.8  # the robot started facing +z, so its left is +x
    assert robot.z == approx(start_z, abs=1e-9)


def test_turning_pivots_on_the_foot_on_the_ground():
    robot = Animator(WALK)
    for _ in range(round(0.3 / DT)):  # mid-stance on the left foot
        robot.update(DT)
    soles = robot.sole_points()
    side = min(soles, key=lambda foot: _contact(soles[foot])[1])
    corner = soles[side].index(_contact(soles[side]))

    robot.turn(30)

    assert robot.sole_points()[side][corner] == approx(soles[side][corner])
    assert robot.heading == approx(30.0)


def test_stopping_brings_the_robot_to_rest():
    robot = Animator(WALK)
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


def _slide_on_the_ground(robot, seconds):
    """Farthest any heel or toe slides while resting on the ground, over the next seconds."""
    slid = {}
    for _ in range(round(seconds / DT)):
        was = robot.sole_points()
        robot.update(DT)
        now = robot.sole_points()
        for side in was:
            for corner, (old, new) in enumerate(zip(was[side], now[side])):
                if old[1] < 1e-3 and new[1] < 1e-3:
                    slid[side, corner] = slid.get((side, corner), 0.0) + math.dist(old[::2], new[::2])
    return max(slid.values(), default=0.0)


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


def test_steering_walks_toward_a_heading_and_letting_go_stops():
    robot = Animator()

    robot.steer(90.0)
    for _ in range(round(1.0 / DT)):
        robot.update(DT)
    assert robot.gait is WALK
    assert robot.heading == approx(90.0)
    start_x, start_z = robot.x, robot.z
    for _ in range(round(1.0 / DT)):
        robot.update(DT)
    assert robot.x - start_x > 0.8  # heading 90 faces +x
    assert robot.z == approx(start_z, abs=1e-9)

    robot.steer(None)
    for _ in range(round(1.5 / DT)):
        robot.update(DT)
    assert robot.gait is IDLE
    rest = (robot.x, robot.z)
    for _ in range(round(0.5 / DT)):
        robot.update(DT)
    assert (robot.x, robot.z) == approx(rest)


def test_steering_with_run_runs():
    robot = Animator()

    robot.steer(0.0, run=True)
    for _ in range(round(1.0 / DT)):
        robot.update(DT)

    assert robot.gait is RUN
    assert robot.speed > 2.5


def test_the_robot_turns_toward_its_heading_the_short_way_at_a_limited_rate():
    robot = Animator()

    robot.steer(270.0)  # a quarter turn to the right
    robot.update(DT)
    assert robot.heading == approx(360.0 - TURN_RATE * DT)
    for _ in range(round(1.0 / DT)):
        robot.update(DT)
    assert robot.heading == approx(270.0)


def test_a_jump_leaves_the_ground_on_both_feet_and_lands_back_standing():
    robot = Animator()

    robot.jump()
    heights = []  # of the lowest point of the feet
    for _ in range(round(1.5 / DT)):
        robot.update(DT)
        heights.append(min(point[1] for foot in robot.sole_points().values() for point in foot))

    assert 0.4 < sum(height > 1e-6 for height in heights) * DT < 0.7  # seconds in the air
    assert max(heights) > 0.25  # m
    assert robot.gait is IDLE
    assert heights[-1] == approx(0.0, abs=1e-9)


def test_jumping_again_in_mid_air_does_nothing():
    robot = Animator()
    robot.jump()
    for _ in range(round(0.6 / DT)):
        robot.update(DT)
    phase = robot.phase

    robot.jump()

    assert robot.gait is JUMP
    assert robot.phase == phase


def test_a_jump_pressed_at_any_moment_of_a_running_stride_takes_off():
    for delay in (i * RUN.period / 10 for i in range(10)):  # across a whole stride, its flights included
        robot = Animator()
        robot.steer(0.0, run=True)
        for _ in range(round((2.0 + delay) / DT)):
            robot.update(DT)

        robot.jump()
        peak = 0.0
        for _ in range(round(1.2 / DT)):
            robot.update(DT)
            peak = max(peak, robot.height)

        assert peak > 1.3, delay  # m of pelvis: a jump's, far above a running step's


def test_a_jump_lands_into_whatever_the_controls_ask_for_by_then():
    robot = Animator()
    robot.jump()
    robot.steer(0.0)  # asked to walk while the jump is under way

    assert robot.gait is JUMP
    for _ in range(round(1.5 / DT)):
        robot.update(DT)
    assert robot.gait is WALK


def test_a_jump_takes_off_and_lands_without_sliding_the_feet():
    robot = Animator()

    robot.jump()

    assert _slide_on_the_ground(robot, 1.5) < 0.01  # m


def _travel(robot, seconds):
    """Frame-by-frame distance along +z, and how far any foot on the ground slid meanwhile."""
    steps, slid = [], 0.0
    for _ in range(round(seconds / DT)):
        z = robot.z
        slid = max(slid, _slide_on_the_ground(robot, DT))
        steps.append(robot.z - z)
    return steps, slid


@pytest.mark.parametrize("run", [False, True], ids=["walk", "run"])
def test_letting_go_slows_the_steps_to_a_standstill_without_stepping_back(run):
    robot = Animator()
    robot.steer(0.0, run=run)
    for _ in range(round(2.0 / DT)):
        robot.update(DT)

    robot.steer(None)
    steps, slid = _travel(robot, 2.0)

    assert sum(step for step in steps if step < 0) > -0.01  # m: no stepping back, a few mm of rocking at most
    assert sum(steps) < 1.5  # m to come to a stop
    assert slid < 0.01
    assert robot.gait is IDLE and robot.speed == approx(0.0)


def test_setting_off_from_standing_neither_steps_back_nor_slides():
    robot = Animator()

    robot.steer(0.0)
    steps, slid = _travel(robot, 2.0)

    assert sum(step for step in steps if step < 0) > -0.01
    assert slid < 0.01
    assert robot.speed == approx(WALK.stance_length / (WALK.duty_factor * WALK.period), rel=0.05)  # full pace


def test_a_frame_of_no_time_changes_nothing():
    # Two timer ticks inside one millisecond give the window a frame of zero seconds.
    robot = Animator(WALK)
    for _ in range(round(0.3 / DT)):
        robot.update(DT)
    before = (robot.x, robot.z, robot.height, robot.speed, robot.phase, dict(robot.pose))

    robot.update(0.0)

    assert (robot.x, robot.z, robot.height, robot.speed, robot.phase, robot.pose) == approx(before)


def test_jumping_on_the_run_carries_the_robot_forward_through_the_air():
    robot = Animator()
    robot.steer(0.0, run=True)
    for _ in range(round(2.0 / DT)):
        robot.update(DT)

    robot.jump()
    start = robot.z
    flight = 0.0
    for _ in range(round(1.5 / DT)):
        z = robot.z
        robot.update(DT)
        if min(point[1] for foot in robot.sole_points().values() for point in foot) > 0.01:
            flight += robot.z - z

    assert flight > 1.0  # m covered in the air: a long jump, not a hop in place
    assert robot.z - start > 1.0
