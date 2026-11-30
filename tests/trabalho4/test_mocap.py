"""Motion-capture playback (trabalho 4.0): stretches of a capture played as steerable gaits."""

import math

import pytest
from pytest import approx

from trabalho4.fisherman import load_fisherman
from trabalho4.hierarchy.bvh import load_bvh
from trabalho4.hierarchy.mocap import FEET, Clip, MocapAnimator
from trabalho4.hierarchy.skeleton import MatrixStack, joint_frames, transform_point

HEADER = """HIERARCHY
ROOT Hips
{
	OFFSET 0.0 90.0 0.0
	CHANNELS 6 Xposition Yposition Zposition Xrotation Yrotation Zrotation
	JOINT LeftUpLeg
	{
		OFFSET 10.0 0.0 0.0
		CHANNELS 3 Xrotation Yrotation Zrotation
		End Site
		{
			OFFSET 0.0 -45.0 0.0
		}
	}
	JOINT RightUpLeg
	{
		OFFSET -10.0 0.0 0.0
		CHANNELS 3 Xrotation Yrotation Zrotation
		End Site
		{
			OFFSET 0.0 -45.0 0.0
		}
	}
}
MOTION
"""


def _capture(frames, heights=None):
    """A capture from (x cm, left hip x-rotation degrees) per frame, 0.1 s apart, the root facing +x 90 cm up
    (or at the heights given, cm). Every joint of its skeleton sits at the root's height."""
    heights = heights or [90.0] * len(frames)
    lines = [f"{x} {y} 0.0 0.0 90.0 0.0 {angle} 0.0 0.0 0.0 0.0 0.0" for (x, angle), y in zip(frames, heights)]
    return load_bvh(HEADER + f"Frames: {len(lines)}\nFrame Time: 0.1\n" + "\n".join(lines) + "\n")


# Walking along +x at 1 m/s (10 cm a frame) while the left hip swings from 0 to 36 degrees.
WALK = _capture([(10.0 * i, 4.0 * i) for i in range(20)])
# Running along +x at 3 m/s while the left hip swings back.
RUN = _capture([(30.0 * i, -3.0 * i) for i in range(20)])


def test_a_clip_travels_at_the_captured_speed_along_the_captured_line():
    clip = Clip("walk", WALK, start=5, end=15)

    sample = clip.sample(0.3)

    assert sample.speed == approx(1.0)
    assert sample.lateral == approx(0.0, abs=1e-9)
    assert sample.height == approx(0.9)
    assert clip.facing == approx(90.0)  # heading of +x


def test_a_looping_clip_has_no_seam_even_when_its_ends_differ():
    clip = Clip("walk", WALK, start=5, end=15)  # the hip is at 20 degrees at the start, 56 at the end

    before, after = clip.sample(clip.duration - 0.001), clip.sample(clip.duration + 0.001)

    assert before.pose["LeftUpLeg:X"] == approx(after.pose["LeftUpLeg:X"], abs=1.0)


def test_steering_moves_the_character_along_its_heading_at_the_clip_speed():
    standing = Clip("idle", _capture([(0.0, 0.0)] * 20), start=5, end=15)
    character = MocapAnimator({"idle": standing, "walk": Clip("walk", WALK, 5, 15)}, WALK.skeleton())

    character.steer(90.0)  # walk toward +x
    for _ in range(30):  # long enough to turn there and fade into the walk
        character.update(1 / 60)
    start_x, start_z = character.x, character.z
    for _ in range(90):
        character.update(1 / 60)

    assert character.gait.name == "walk"
    assert character.x - start_x == approx(1.5)  # 1.5 s at 1 m/s
    assert character.z == approx(start_z, abs=1e-9)
    assert character.speed == approx(1.0)


def test_a_jump_plays_once_and_hands_back_to_the_steered_gait():
    standing = Clip("idle", _capture([(0.0, 0.0)] * 20), start=5, end=15)
    hop = Clip("jump", _capture([(0.0, 0.0)] * 20), start=5, end=15, loop=False)
    character = MocapAnimator({"idle": standing, "walk": Clip("walk", WALK, 5, 15), "jump": hop}, WALK.skeleton())

    character.jump()
    assert character.gait.name == "jump"
    for _ in range(90):  # 1.5 s, past the 1 s hop
        character.update(1 / 60)

    assert character.gait.name == "idle"


def _lowest_foot(character):
    """World (x, z) and height of the lowest toe or ankle of a captured character."""
    stack = MatrixStack()
    character.place(stack)
    frames = joint_frames(character.skeleton, character.pose, stack)
    points = [transform_point(frames[joint], (0.0, 0.0, 0.0)) for joint in FEET if joint in frames]
    return min(points, key=lambda point: point[1])


def test_the_fisherman_turns_about_his_planted_foot():
    fisherman, _ = load_fisherman()
    fisherman.steer(0.0)
    for _ in range(round(0.8 / (1 / 60))):
        fisherman.update(1 / 60)
    x, _, z = _lowest_foot(fisherman)

    fisherman.turn(30.0)

    after_x, _, after_z = _lowest_foot(fisherman)
    assert (after_x, after_z) == approx((x, z), abs=1e-9)
    assert fisherman.heading == approx(30.0)


def test_a_jump_on_the_move_carries_the_run_up_speed_only_while_in_the_air():
    # In place, on the floor -- but 50 cm up, off the ground, from 0.7 s to 1.2 s into the clip.
    hop = Clip("jump", _capture([(0.0, 0.0)] * 30, heights=[0.0] * 12 + [50.0] * 6 + [0.0] * 12), 5, 25, loop=False)
    standing = Clip("idle", _capture([(0.0, 0.0)] * 20), start=5, end=15)
    character = MocapAnimator({"idle": standing, "walk": Clip("walk", WALK, 5, 15), "jump": hop}, WALK.skeleton())
    character.steer(0.0)
    for _ in range(30):  # into the walk, 1 m/s
        character.update(1 / 60)

    character.jump()
    for _ in range(30):
        character.update(1 / 60)
    assert character.speed == approx(0.0)  # still on the ground: the feet do not skate
    for _ in range(27):
        character.update(1 / 60)
    assert character.speed == approx(1.0)  # in the air at the run-up's speed
    for _ in range(30):
        character.update(1 / 60)
    assert character.speed == approx(0.0)  # landed


def _largest_hip_step(commands):
    """Largest change of the left hip (degrees) from one frame to the next, steered by (frames, heading, run)."""
    standing = Clip("idle", _capture([(0.0, 0.0)] * 20), start=5, end=15)
    clips = {"idle": standing, "walk": Clip("walk", WALK, 5, 15), "run": Clip("run", RUN, 5, 15)}
    character = MocapAnimator(clips, WALK.skeleton())
    largest, hip = 0.0, character.pose["LeftUpLeg:X"]
    for frames, heading, run in commands:
        for _ in range(frames):
            character.steer(heading, run)
            character.update(1 / 60)
            largest, hip = max(largest, abs(character.pose["LeftUpLeg:X"] - hip)), character.pose["LeftUpLeg:X"]
    return largest


@pytest.mark.parametrize(
    "commands",
    [
        [(60, 0.0, False), (2, None, False), (60, 270.0, False)],
        [(60, 0.0, False), (6, None, False), (60, 180.0, False)],
        [(60, None, False), (1, 0.0, False), (60, 0.0, True)],
        [(60, 0.0, False), (6, 0.0, True), (60, 0.0, False)],
    ],
    ids=["new-key-just-after-letting-go", "opposite-key-held-over", "shift-just-after-the-arrow", "tap-of-shift"],
)
def test_changing_its_mind_in_the_middle_of_a_fade_never_snaps_the_pose(commands):
    assert _largest_hip_step(commands) < 6.0  # degrees a frame: a fade moves it 4 at most, the snaps were 17 to 31


def _holding(left_hip):
    """A capture standing still, the left hip turned by (x, y, z) degrees about X, Y and Z in turn."""
    line = "0.0 90.0 0.0 0.0 90.0 0.0 {} {} {} 0.0 0.0 0.0".format(*left_hip)
    return load_bvh(HEADER + "Frames: 20\nFrame Time: 0.1\n" + "\n".join([line] * 20) + "\n")


def test_a_fade_turns_each_joint_the_short_way_however_the_captures_write_its_angles():
    # (10, 0, 0) and (190, 180, 180) are one and the same turn of the hip, written two ways.
    clips = {"idle": Clip("idle", _holding((10.0, 0.0, 0.0)), 5, 15), "walk": Clip("walk", _holding((190.0, 180.0, 180.0)), 5, 15)}
    character = MocapAnimator(clips, WALK.skeleton())
    foot = transform_point(joint_frames(character.skeleton, character.pose)["LeftUpLeg"], (0.0, -0.45, 0.0))

    character.steer(0.0)  # fade from one capture into the other
    for _ in range(30):
        character.update(1 / 60)
        moved = transform_point(joint_frames(character.skeleton, character.pose)["LeftUpLeg"], (0.0, -0.45, 0.0))
        assert moved == approx(foot, abs=1e-6)  # the leg holds still: nothing to blend


def _turning(degrees, drift=0.0):
    """A capture standing in place whose hips turn by `degrees` to the left from frame 5 to frame 15,
    drifting `drift` cm along z meanwhile."""
    share = [min(max(i - 5, 0), 10) / 10 for i in range(20)]
    lines = [f"0.0 90.0 {drift * s} 0.0 {90.0 + degrees * s} 0.0 0.0 0.0 0.0 0.0 0.0 0.0" for s in share]
    return load_bvh(HEADER + "Frames: 20\nFrame Time: 0.1\n" + "\n".join(lines) + "\n")


def _world_hips(character):
    """Where the character's hips are in the world, and which way they face (heading, degrees)."""
    stack = MatrixStack()
    character.place(stack)
    frames = joint_frames(character.skeleton, character.pose, stack)
    left, right = (transform_point(frames[joint], (0.0, 0.0, 0.0)) for joint in ("LeftUpLeg", "RightUpLeg"))
    center = tuple((a + b) / 2 for a, b in zip(left, right))
    return center, math.degrees(math.atan2(-(left[2] - right[2]), left[0] - right[0]))


def _spinner():
    standing = Clip("idle", _capture([(0.0, 0.0)] * 20), start=5, end=15)
    spin = Clip("spin", _turning(90.0, drift=20.0), start=5, end=15, loop=False)  # a quarter turn left, 1 s
    hop = Clip("jump", _capture([(0.0, 0.0)] * 20), start=5, end=15, loop=False)
    return MocapAnimator({"idle": standing, "walk": Clip("walk", WALK, 5, 15), "jump": hop, "spin": spin}, WALK.skeleton())


def test_a_standing_jump_spins_and_a_jump_on_the_move_does_not():
    character = _spinner()
    character.jump()
    assert character.gait.name == "spin"

    character = _spinner()
    character.steer(0.0)
    for _ in range(30):
        character.update(1 / 60)
    character.jump()
    assert character.gait.name == "jump"


def test_after_a_spin_the_character_keeps_facing_where_it_landed():
    character = _spinner()
    character.jump()
    hips = []
    for _ in range(90):  # the 1 s spin, then the fade back to standing
        character.update(1 / 60)
        hips.append(_world_hips(character))

    assert character.gait.name == "idle"
    assert character.heading == approx(90.0)  # the quarter turn the spin made, now the character's own
    assert hips[-1][1] == approx(hips[59][1], abs=0.5)  # no twisting back after landing
    steps = [math.dist(a[0], b[0]) for a, b in zip(hips, hips[1:])]
    assert max(steps) < 0.03  # m a frame: the hips glide (2 cm/frame of drift), never jump


def test_between_two_captured_frames_each_joint_turns_the_short_way():
    # Every other frame writes the same turn of the hip the other way: (10, 0, 0) or (190, 180, 180).
    lines = ["0.0 90.0 0.0 0.0 90.0 0.0 {} {} {} 0.0 0.0 0.0".format(*((10, 0, 0) if i % 2 else (190, 180, 180))) for i in range(20)]
    flickering = load_bvh(HEADER + "Frames: 20\nFrame Time: 0.1\n" + "\n".join(lines) + "\n")
    character = MocapAnimator({"idle": Clip("idle", flickering, 5, 15), "walk": Clip("walk", WALK, 5, 15)}, WALK.skeleton())
    foot = transform_point(joint_frames(character.skeleton, character.pose)["LeftUpLeg"], (0.0, -0.45, 0.0))

    for _ in range(30):  # 0.5 s: between frames most of the time
        character.update(1 / 60)
        moved = transform_point(joint_frames(character.skeleton, character.pose)["LeftUpLeg"], (0.0, -0.45, 0.0))
        assert moved == approx(foot, abs=1e-6)
