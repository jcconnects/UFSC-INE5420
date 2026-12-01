"""Model the fisherman in Blender, headless:

    blender -b --factory-startup --python trabalho4/blender/make_fisherman.py -- \\
        <capture.bvh> <out.obj> <out.blend> [<preview.png>]

An original, stylized Azorean fisherman -- straw hat, grey beard, striped
shirt with the sleeves rolled up, trousers rolled up over yellow rubber boots,
a wicker basket on his back -- built from primitives around the rest pose of
the motion-capture skeleton, one set of pieces per bone. Each piece goes into
the OBJ in its joint's own frame (in the rest pose every joint frame is just a
translation), so the OpenGL program hangs it on that joint and the
matrix-stack traversal carries it along with the captured motion. Blender is
Z-up and the program Y-up: (x, y, z) here is (x, -z, y) in Blender.

A material with an AI-made texture next to the OBJ (textures/<material>.jpg, from
trabalho4/genai/make_textures.py) gets it in the MTL as map_Kd.
"""

import sys
from collections import defaultdict
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trabalho4.hierarchy.bvh import load_bvh  # noqa: E402
from trabalho4.hierarchy.skeleton import joint_frames, transform_point  # noqa: E402

COLORS = {
    "skin": (0.86, 0.64, 0.5),
    "shirt": (0.93, 0.93, 0.9),
    "stripe": (0.13, 0.22, 0.45),
    "trousers": (0.42, 0.37, 0.27),
    "cuff": (0.36, 0.32, 0.23),
    "belt": (0.25, 0.15, 0.08),
    "boot": (0.96, 0.76, 0.12),
    "straw": (0.88, 0.76, 0.45),
    "band": (0.6, 0.12, 0.1),
    "beard": (0.55, 0.53, 0.5),
    "eye": (0.08, 0.08, 0.1),
    "wicker": (0.62, 0.46, 0.25),
}


def to_blender(point):
    x, y, z = point
    return Vector((x, -z, y))


def to_ours(vector):
    return vector.x, vector.z, -vector.y


def material(name):
    found = bpy.data.materials.get(name)
    if found is None:
        found = bpy.data.materials.new(name)
        found.diffuse_color = (*COLORS[name], 1.0)
    return found


def hang(joint, obj, color):
    """Tag a piece with the joint it hangs on and its material."""
    obj["joint"] = joint
    obj.name = f"{joint}.{color}"
    obj.data.materials.append(material(color))
    return obj


def limb(joint, a, b, radius, color, start=0.0, end=1.0, radius_end=None, sides=14):
    """A (tapered) cylinder along the bone from a to b, over the stretch start..end of it."""
    p0, p1 = to_blender(a).lerp(to_blender(b), start), to_blender(a).lerp(to_blender(b), end)
    bpy.ops.mesh.primitive_cone_add(
        vertices=sides, radius1=radius, radius2=radius if radius_end is None else radius_end,
        depth=(p1 - p0).length, location=(p0 + p1) / 2,
    )
    obj = bpy.context.active_object
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = Vector((0.0, 0.0, 1.0)).rotation_difference(p1 - p0)
    return hang(joint, obj, color)


def box(joint, center, size, color):
    """A box centered at center with size (x, y, z)."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=to_blender(center))
    obj = bpy.context.active_object
    obj.scale = (size[0], size[2], size[1])
    return hang(joint, obj, color)


def disc(joint, center, radius, height, color, sides=20):
    """An upright cylinder (hat brim, hat crown, basket)."""
    bpy.ops.mesh.primitive_cylinder_add(vertices=sides, radius=radius, depth=height, location=to_blender(center))
    return hang(joint, bpy.context.active_object, color)


def ball(joint, center, radius, color, scale=(1.0, 1.0, 1.0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=18, ring_count=12, radius=radius, location=to_blender(center))
    obj = bpy.context.active_object
    obj.scale = (scale[0], scale[2], scale[1])
    return hang(joint, obj, color)


def offset(point, dx=0.0, dy=0.0, dz=0.0):
    return point[0] + dx, point[1] + dy, point[2] + dz


def build(rest):
    """The fisherman, around the rest pose `rest` (joint name -> position, meters, Y up)."""
    hips, spine, head = rest["Hips"], rest["Spine"], rest["Head"]
    shoulder_y = rest["LeftArm"][1]
    half_width = (rest["LeftArm"][0] - rest["RightArm"][0]) / 2

    # Trousers and belt on the hips.
    box("Hips", offset(hips, dy=-0.03), (2 * rest["LeftUpLeg"][0] + 0.2, 0.2, 0.22), "trousers")
    box("Hips", offset(hips, dy=0.08), (2 * rest["LeftUpLeg"][0] + 0.21, 0.04, 0.23), "belt")

    # Striped shirt from the belt to the shoulders, a basket on the back, the neck.
    bottom, top = hips[1] + 0.1, shoulder_y + 0.06
    bands = 9
    for i in range(bands):
        y0 = bottom + (top - bottom) * i / bands
        width = 2 * (half_width - 0.02) * (0.88 + 0.12 * i / bands)
        box("Spine", (spine[0], y0 + (top - bottom) / bands / 2, spine[2]), (width, (top - bottom) / bands, 0.24),
            "stripe" if i % 2 else "shirt")
    disc("Spine", (spine[0], shoulder_y - 0.12, spine[2] - 0.2), 0.11, 0.26, "wicker")
    disc("Spine", (spine[0], shoulder_y + 0.02, spine[2] - 0.2), 0.115, 0.03, "belt")
    limb("Spine", (spine[0], top - 0.02, spine[2]), head, 0.05, "skin")

    # Head: skull, beard, nose, eyes, straw hat with a red band.
    skull = offset(head, dy=0.1, dz=0.01)
    ball("Head", skull, 0.105, "skin", scale=(0.95, 1.1, 1.0))
    box("Head", offset(skull, dy=-0.07, dz=0.06), (0.16, 0.1, 0.09), "beard")
    box("Head", offset(skull, dy=-0.005, dz=0.105), (0.03, 0.04, 0.04), "skin")
    for side in (-1, 1):
        box("Head", offset(skull, dx=0.035 * side, dy=0.03, dz=0.095), (0.022, 0.022, 0.012), "eye")
    disc("Head", offset(skull, dy=0.075), 0.21, 0.02, "straw", sides=28)
    disc("Head", offset(skull, dy=0.125), 0.105, 0.09, "straw")
    disc("Head", offset(skull, dy=0.095), 0.108, 0.025, "band")

    for side in ("Left", "Right"):
        arm, fore, hand = rest[f"{side}Arm"], rest[f"{side}ForeArm"], rest[f"{side}Hand"]
        hand_end = rest.get(f"{side}HandEnd", offset(hand, dx=0.09 if side == "Left" else -0.09))
        # Striped sleeve rolled up to the elbow, bare forearm, hand and thumb.
        for i, color in enumerate(("shirt", "stripe", "shirt", "stripe", "shirt")):
            limb(f"{side}Arm", arm, fore, 0.06 - 0.003 * i, color, start=i / 5, end=(i + 1) / 5)
        limb(f"{side}ForeArm", fore, hand, 0.058, "shirt", end=0.12)
        limb(f"{side}ForeArm", fore, hand, 0.045, "skin", start=0.1, radius_end=0.038)
        limb(f"{side}Hand", hand, hand_end, 0.042, "skin", radius_end=0.034)
        if f"{side}HandThumb2" in rest:
            limb(f"{side}HandThumb1", rest[f"{side}HandThumb1"], rest[f"{side}HandThumb2"], 0.016, "skin")

        up, knee, ankle = rest[f"{side}UpLeg"], rest[f"{side}Leg"], rest[f"{side}Foot"]
        toe, toe_end = rest[f"{side}ToeBase"], rest[f"{side}ToeEnd"]
        sole = min(toe[1], toe_end[1]) - 0.025
        # Trouser leg rolled up below the knee, over a yellow rubber boot.
        limb(f"{side}UpLeg", up, knee, 0.095, "trousers", radius_end=0.075)
        limb(f"{side}Leg", knee, ankle, 0.073, "trousers", end=0.32)
        limb(f"{side}Leg", knee, ankle, 0.083, "cuff", start=0.3, end=0.42)
        limb(f"{side}Leg", knee, ankle, 0.072, "boot", start=0.42, end=1.0, radius_end=0.066)
        heel, front = ankle[2] - 0.06, toe[2] + 0.01
        box(f"{side}Foot", (ankle[0], (sole + ankle[1]) / 2, (heel + front) / 2), (0.12, ankle[1] - sole + 0.02, front - heel), "boot")
        box(f"{side}ToeBase", ((toe[0] + toe_end[0]) / 2, sole + 0.04, (toe[2] + toe_end[2]) / 2 + 0.01),
            (0.115, 0.08, toe_end[2] - toe[2] + 0.04), "boot")


def export_obj(path, rest):
    """Write every piece in its joint's frame, grouped as one OBJ object per joint, with its MTL."""
    path = Path(path)
    lines = ["# Azorean fisherman: one object per joint, coordinates in that joint's frame (meters, Y up)",
             f"mtllib {path.with_suffix('.mtl').name}"]
    pieces = defaultdict(list)
    for obj in bpy.context.scene.objects:
        if "joint" in obj:
            pieces[obj["joint"]].append(obj)
    vertices = normals = 0
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for joint, objects in pieces.items():
        lines.append(f"o {joint}")
        origin = rest[joint]
        for obj in objects:
            evaluated = obj.evaluated_get(depsgraph)
            mesh = evaluated.to_mesh()
            matrix = obj.matrix_world
            normal_matrix = matrix.to_3x3().inverted().transposed()
            lines.append(f"usemtl {obj.data.materials[0].name}")
            for vertex in mesh.vertices:
                x, y, z = to_ours(matrix @ vertex.co)
                lines.append(f"v {x - origin[0]:.5f} {y - origin[1]:.5f} {z - origin[2]:.5f}")
            for polygon in mesh.polygons:
                lines.append("vn {:.4f} {:.4f} {:.4f}".format(*to_ours((normal_matrix @ polygon.normal).normalized())))
                normals += 1
                lines.append("f " + " ".join(f"{vertices + index + 1}//{normals}" for index in polygon.vertices))
            vertices += len(mesh.vertices)
            evaluated.to_mesh_clear()
    path.write_text("\n".join(lines) + "\n")
    textures = path.parent / "textures"
    mtl = [
        f"newmtl {name}\nKd {r:.3f} {g:.3f} {b:.3f}\n"
        + (f"map_Kd textures/{name}.jpg\n" if (textures / f"{name}.jpg").is_file() else "")
        for name, (r, g, b) in COLORS.items()
    ]
    path.with_suffix(".mtl").write_text("".join(mtl))


def render_preview(path):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.color_type = "MATERIAL"
    scene.render.resolution_x, scene.render.resolution_y = 900, 1100
    bpy.ops.object.camera_add(location=(1.9, -3.1, 0.5))
    camera = bpy.context.active_object
    camera.rotation_euler = (Vector((0.0, 0.0, -0.05)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = camera
    scene.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)


def main():
    arguments = sys.argv[sys.argv.index("--") + 1:]
    capture, obj_path, blend_path = arguments[:3]
    motion = load_bvh(Path(capture).read_text())
    frames = joint_frames(motion.skeleton(), {})  # rest pose: every angle zero
    rest = {name: transform_point(matrix, (0.0, 0.0, 0.0)) for name, matrix in frames.items() if ":" not in name}
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    build(rest)
    export_obj(obj_path, rest)
    bpy.ops.wm.save_as_mainfile(filepath=str(Path(blend_path).resolve()))
    if len(arguments) > 3:
        render_preview(Path(arguments[3]).resolve())
    print(f"FISHERMAN {len([o for o in bpy.context.scene.objects if 'joint' in o])} pieces")


main()
