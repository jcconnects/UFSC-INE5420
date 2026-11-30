"""Motion-capture playback (trabalho 4.0): stretches of a capture played as steerable gaits."""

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


def _capture(frames):
    """A capture from (x cm, left hip x-rotation degrees) per frame, 0.1 s apart, the root facing +x."""
    lines = [f"{x} 90.0 0.0 0.0 90.0 0.0 {angle} 0.0 0.0 0.0 0.0 0.0" for x, angle in frames]
    return load_bvh(HEADER + f"Frames: {len(lines)}\nFrame Time: 0.1\n" + "\n".join(lines) + "\n")


# Walking along +x at 1 m/s (10 cm a frame) while the left hip swings from 0 to 36 degrees.
WALK = _capture([(10.0 * i, 4.0 * i) for i in range(20)])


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


def test_jumping_on_the_move_leaps_forward_and_standing_jumps_in_place():
    standing = Clip("idle", _capture([(0.0, 0.0)] * 20), start=5, end=15)
    hop = Clip("jump", _capture([(0.0, 0.0)] * 20), start=5, end=15, loop=False)
    leap = Clip("leap", WALK, start=5, end=15, loop=False)  # 1 m/s along its line
    character = MocapAnimator({"idle": standing, "walk": Clip("walk", WALK, 5, 15), "jump": hop, "leap": leap}, WALK.skeleton())

    character.steer(0.0)
    for _ in range(30):
        character.update(1 / 60)
    character.jump()
    assert character.gait.name == "leap"
    start_z = character.z
    for _ in range(30):
        character.update(1 / 60)
    assert character.z - start_z == approx(0.5, abs=0.05)  # carried along at the leap's 1 m/s

    character.steer(None)
    for _ in range(120):
        character.update(1 / 60)
    character.jump()
    assert character.gait.name == "jump"
