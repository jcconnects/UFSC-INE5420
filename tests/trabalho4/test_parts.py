"""Mesh parts (trabalho 4.0): the Blender model's pieces, hung on the skeleton's joints."""

from pathlib import Path

from pytest import approx

from trabalho4.hierarchy.bvh import load_bvh
from trabalho4.hierarchy.parts import load_parts
from trabalho4.hierarchy.skeleton import joints

ASSETS = Path(__file__).resolve().parents[2] / "trabalho4" / "assets"

OBJ = """mtllib model.mtl
o LeftArm
usemtl skin
v 0 0 0
v 1 0 0
v 1 1 0
v 0 1 0
vn 0 0 1
f 1//1 2//1 3//1 4//1
o Head
usemtl straw
v 0 0 0
v 0 1 0
v 0 0 1
vn 1 0 0
f 5//2 6//2 7//2
"""
MTL = "newmtl skin\nKd 0.9 0.6 0.5\nnewmtl straw\nKd 0.9 0.8 0.4\n"


def test_faces_are_grouped_by_joint_with_their_color_and_normal():
    parts = load_parts(OBJ, MTL)

    assert set(parts) == {"LeftArm", "Head"}
    arm = parts["LeftArm"][0]
    assert arm.color == approx((0.9, 0.6, 0.5))
    assert arm.normal == approx((0.0, 0.0, 1.0))
    assert arm.vertices == [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (1.0, 1.0, 0.0), (0.0, 1.0, 0.0)]
    assert parts["Head"][0].vertices == [(0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)]  # indices run across objects


def test_every_piece_of_the_fisherman_hangs_on_a_joint_of_the_captured_skeleton():
    parts = load_parts((ASSETS / "fisherman.obj").read_text(), (ASSETS / "fisherman.mtl").read_text())
    skeleton = load_bvh((ASSETS / "mocap" / "walk.bvh").read_text()).skeleton()

    assert set(parts) <= {joint.name for joint in joints(skeleton)}
    assert {"Hips", "Head", "LeftUpLeg", "RightFoot"} <= set(parts)
