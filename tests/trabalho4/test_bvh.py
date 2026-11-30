"""BVH motion capture (trabalho 4.0): reading the file and posing its hierarchy."""

from pytest import approx

from trabalho4.hierarchy.bvh import load_bvh
from trabalho4.hierarchy.skeleton import joint_frames, transform_point

SAMPLE = """HIERARCHY
ROOT Take:Solving:Hips
{
	OFFSET 0.0 100.0 0.0
	CHANNELS 6 Xposition Yposition Zposition Xrotation Yrotation Zrotation
	JOINT Take:Solving:Spine
	{
		OFFSET 0.0 50.0 0.0
		CHANNELS 3 Xrotation Yrotation Zrotation
		End Site
		{
			OFFSET 0.0 30.0 0.0
		}
	}
}
MOTION
Frames: 3
Frame Time: 0.5
10.0 100.0 0.0 0.0 0.0 0.0 0.0 0.0 0.0
10.0 100.0 0.0 0.0 0.0 90.0 0.0 0.0 0.0
10.0 100.0 0.0 0.0 0.0 0.0 90.0 90.0 0.0
"""


def _spine(motion, frame):
    """Where the spine's joint and the tip of its bone are, in meters, from the hips, at a frame."""
    _, pose = motion.pose(frame)
    frames = joint_frames(motion.skeleton(), pose)
    return transform_point(frames["Spine"], (0.0, 0.0, 0.0)), transform_point(frames["Spine"], (0.0, 0.3, 0.0))


def test_reads_the_hierarchy_without_its_namespace_and_the_frames():
    motion = load_bvh(SAMPLE)

    assert motion.joint_names == ["Hips", "Spine"]
    assert motion.frame_time == 0.5
    assert len(motion.frames) == 3


def test_the_root_moves_and_turns_its_children_in_meters():
    motion = load_bvh(SAMPLE)

    root, _ = motion.pose(1)
    spine, _ = _spine(motion, 1)

    assert root == approx((0.1, 1.0, 0.0))  # centimeters in the file
    assert spine == approx((-0.5, 0.0, 0.0))  # 90 degrees about z turns the spine's +y offset to -x


def test_rotations_apply_in_the_order_the_channels_list_them():
    motion = load_bvh(SAMPLE)

    _, tip = _spine(motion, 2)

    # X then Y: the y-rotation leaves the bone's +y alone, then the x-rotation tips it to +z.
    assert tip == approx((0.0, 0.5, 0.3))
