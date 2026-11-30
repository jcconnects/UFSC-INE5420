"""Convert motion-capture FBX files to BVH, headless in Blender:

    blender -b --factory-startup --python trabalho4/blender/fbx_to_bvh.py -- in.fbx out.bvh [in2.fbx out2.bvh ...]

The class captures come as FBX; BVH is the plain-text motion-capture format
the OpenGL program reads. Bones are imported with Automatic Bone Orientation,
as the course's motion-capture tutorial asks.
"""

import sys

import bpy

arguments = sys.argv[sys.argv.index("--") + 1:]
for source, target in zip(arguments[::2], arguments[1::2]):
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    for action in list(bpy.data.actions):
        bpy.data.actions.remove(action)
    bpy.ops.import_scene.fbx(filepath=source, automatic_bone_orientation=True)
    armature = next(obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE")
    bpy.context.view_layer.objects.active = armature
    armature.select_set(True)
    start, end = (round(frame) for frame in armature.animation_data.action.frame_range)
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = start, end
    bpy.ops.export_anim.bvh(filepath=target, frame_start=start, frame_end=end)
    print(f"CONVERTED {source} -> {target} frames {start}..{end}")
