"""Mesh parts (trabalho 4.0): the Blender model's pieces, hung on the skeleton's joints."""

import os
from pathlib import Path

from pytest import approx

from trabalho4.hierarchy.bvh import load_bvh
from trabalho4.hierarchy.parts import load_parts, planar_uvs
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
    assert arm.texture is None and arm.uvs == ()  # no map_Kd: a plain color


def test_a_textured_material_gives_its_faces_the_image_and_planar_texture_coordinates():
    quad = "o Spine\nusemtl knit\nv 0 0 0\nv 0.25 0 0\nv 0.25 0.25 0\nv 0 0.25 0\nvn 0 0 1\nf 1//1 2//1 3//1 4//1\n"
    mtl = "newmtl knit\nKd 1 1 1\nmap_Kd textures/knit.jpg\n"

    face = load_parts(quad, mtl, "assets")["Spine"][0]

    assert face.texture == os.path.join("assets", "textures", "knit.jpg")  # relative to the MTL's folder
    assert face.uvs == ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))  # one tile is 0.25 m


def test_the_planar_projection_drops_the_axis_the_face_looks_along():
    vertex = (0.5, 0.25, 0.75)

    assert planar_uvs([vertex], (0.9, 0.1, 0.0), tile=0.25) == ((3.0, 1.0),)  # facing x: (z, y)
    assert planar_uvs([vertex], (0.0, -1.0, 0.2), tile=0.25) == ((2.0, 3.0),)  # facing y: (x, z)
    assert planar_uvs([vertex], (0.1, 0.0, -0.8), tile=0.25) == ((2.0, 1.0),)  # facing z: (x, y)


def test_every_piece_of_the_fisherman_hangs_on_a_joint_of_the_captured_skeleton():
    parts = load_parts((ASSETS / "fisherman.obj").read_text(), (ASSETS / "fisherman.mtl").read_text())
    skeleton = load_bvh((ASSETS / "mocap" / "walk.bvh").read_text()).skeleton()

    assert set(parts) <= {joint.name for joint in joints(skeleton)}
    assert {"Hips", "Head", "LeftUpLeg", "RightFoot"} <= set(parts)


def test_the_fisherman_wears_the_ai_made_textures_and_every_image_is_in_the_assets():
    parts = load_parts((ASSETS / "fisherman.obj").read_text(), (ASSETS / "fisherman.mtl").read_text(), str(ASSETS))

    textures = {face.texture for faces in parts.values() for face in faces if face.texture}

    assert len(textures) == 7  # shirt, stripe, trousers, belt, boot, straw, wicker (trabalho4/genai/make_textures.py)
    assert all(Path(texture).is_file() for texture in textures)
