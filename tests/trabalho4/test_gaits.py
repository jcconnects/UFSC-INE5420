"""Gaits (trabalho 4.0): joint-angle curves of walking, running and standing."""

import pytest
from pytest import approx

from trabalho4.hierarchy.gaits import IDLE, RUN, WALK, Curve

LIMB_JOINTS = ("hip", "knee", "ankle", "shoulder", "elbow")
PHASES = [i / 40 for i in range(40)]


def _sweep(gait, joint):
    """A joint's angle sampled over one stride."""
    return [gait.pose(phase)[joint] for phase in PHASES]


def test_a_curve_passes_through_its_keys_on_both_sides_of_the_loop():
    curve = Curve(((0.0, 10.0), (0.3, -5.0), (0.7, 40.0)))

    assert [curve(0.0), curve(0.3), curve(0.7), curve(1.0), curve(-0.3)] == approx([10.0, -5.0, 40.0, 10.0, 40.0])


@pytest.mark.parametrize("gait", [WALK, RUN], ids=lambda gait: gait.name)
def test_the_stride_loops_without_a_jump(gait):
    step = 0.001
    previous = gait.pose(0.0)
    for i in range(1, 1001):  # the last step wraps from 0.999 back to phase 0
        current = gait.pose(i * step)
        for joint, angle in current.items():
            assert abs(angle - previous[joint]) < 1.0, (joint, i * step)
        previous = current


@pytest.mark.parametrize("gait", [WALK, RUN], ids=lambda gait: gait.name)
def test_each_arm_swings_against_its_own_leg(gait):
    left_foot_strike = gait.pose(0.0)

    assert left_foot_strike["left_hip"] > 0  # left leg reaching forward...
    assert left_foot_strike["left_shoulder"] < 0  # ...left arm back
    assert left_foot_strike["right_shoulder"] > 0  # right arm forward


def test_running_is_a_quicker_bigger_stride_than_walking():
    def swing_range(gait, joint):
        angles = _sweep(gait, joint)
        return max(angles) - min(angles)

    assert RUN.period < WALK.period
    assert swing_range(RUN, "left_hip") > swing_range(WALK, "left_hip")
    assert max(_sweep(RUN, "left_knee")) > max(_sweep(WALK, "left_knee"))
    assert swing_range(RUN, "left_shoulder") > swing_range(WALK, "left_shoulder")
    assert min(_sweep(RUN, "left_elbow")) > max(_sweep(WALK, "left_elbow"))  # arms held bent
    assert RUN.pose(0.0)["waist"] > WALK.pose(0.0)["waist"]  # leaning into it


def test_duty_factors_match_the_professors_gait_charts():
    assert WALK.duty_factor == approx(0.6, abs=0.05)
    assert 0.3 <= RUN.duty_factor <= 0.45


def test_walking_always_keeps_a_foot_down_while_running_takes_flight():
    assert all(WALK.support_leg(phase) for phase in PHASES)
    assert any(RUN.support_leg(phase) is None for phase in PHASES)


def test_the_body_rides_on_the_foot_that_landed_last():
    assert WALK.support_leg(0.05) == "left"
    assert WALK.support_leg(0.55) == "right"  # the left foot is still down, but the right just landed
    assert RUN.support_leg(0.2) == "left"
    assert RUN.support_leg(0.45) is None  # between the left toe-off and the right strike
    assert RUN.support_leg(0.6) == "right"


def test_standing_holds_one_pose_on_both_feet_kept_level():
    poses = [IDLE.pose(phase) for phase in PHASES]

    assert all(pose == approx(poses[0]) for pose in poses)
    assert all(IDLE.support_leg(phase) for phase in PHASES)
    stand = poses[0]
    assert stand["left_hip"] - stand["left_knee"] + stand["left_ankle"] == approx(0.0)


@pytest.mark.parametrize("gait", [WALK, RUN], ids=lambda gait: gait.name)
def test_the_right_side_repeats_the_left_half_a_stride_later(gait):
    for phase in PHASES:
        now, half_stride_later = gait.pose(phase), gait.pose(phase + 0.5)
        for joint in LIMB_JOINTS:
            assert half_stride_later[f"right_{joint}"] == approx(now[f"left_{joint}"])
