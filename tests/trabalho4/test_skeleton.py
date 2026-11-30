"""Biped skeleton (trabalho 4.0): the hierarchy and its matrix-stack walk."""

from pytest import approx

from trabalho4.hierarchy.skeleton import build_biped, joint_frames, joints, transform_point


def _positions(pose):
    """World position of every joint origin for a pose."""
    frames = joint_frames(build_biped(), pose)
    return {name: transform_point(matrix, (0.0, 0.0, 0.0)) for name, matrix in frames.items()}


def test_every_joint_has_its_own_name():
    names = [joint.name for joint in joints(build_biped())]

    assert len(names) == len(set(names))
    assert {"pelvis", "waist", "neck", "left_hip", "right_ankle", "left_shoulder", "right_wrist"} <= set(names)


def test_hip_flexion_swings_the_whole_leg_forward():
    rest = _positions({})
    hip_x, hip_y, hip_z = rest["left_hip"]
    leg = hip_y - rest["left_ankle"][1]

    bent = _positions({"left_hip": 90})

    assert bent["left_ankle"] == approx((hip_x, hip_y, hip_z + leg))


def test_knee_bends_backward_in_the_frame_the_hip_turned():
    rest = _positions({})
    hip_x, hip_y, hip_z = rest["left_hip"]
    thigh = hip_y - rest["left_knee"][1]
    shin = rest["left_knee"][1] - rest["left_ankle"][1]

    # Thigh straight ahead, then the knee folds the shin straight down.
    bent = _positions({"left_hip": 90, "left_knee": 90})

    assert bent["left_knee"] == approx((hip_x, hip_y, hip_z + thigh))
    assert bent["left_ankle"] == approx((hip_x, hip_y - shin, hip_z + thigh))


def test_a_joint_moves_its_own_limb_and_leaves_the_rest_in_place():
    rest = _positions({})

    bent = _positions({"left_hip": 40, "left_knee": 70, "left_ankle": 20})

    moved = {name for name in rest if bent[name] != approx(rest[name])}
    assert moved == {"left_knee", "left_ankle"}


def test_curling_an_arm_held_forward_points_the_forearm_up():
    rest = _positions({})
    shoulder_x, shoulder_y, shoulder_z = rest["left_shoulder"]
    upper_arm = shoulder_y - rest["left_elbow"][1]
    forearm = rest["left_elbow"][1] - rest["left_wrist"][1]

    curl = _positions({"left_shoulder": 90, "left_elbow": 90})

    assert curl["left_wrist"] == approx((shoulder_x, shoulder_y + forearm, shoulder_z + upper_arm))


def test_leaning_the_waist_carries_head_and_arms_forward_but_not_the_legs():
    rest = _positions({})

    lean = _positions({"waist": 20})

    for name in ("left_hip", "left_knee", "left_ankle", "right_hip", "right_knee", "right_ankle"):
        assert lean[name] == approx(rest[name])
    for name in ("neck", "left_shoulder", "right_shoulder"):
        assert lean[name][2] > rest[name][2] + 0.05
    # The hands hang below the waist, so the same lean swings them back.
    for name in ("left_wrist", "right_wrist"):
        assert lean[name][2] < rest[name][2]
