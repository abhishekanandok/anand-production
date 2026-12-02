"""Blender 3D Abstract Data Visualization procedural template."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # type: ignore
from common_bpy import animate_camera, load_params, setup_scene_base

params = load_params()
scene, total_frames = setup_scene_base(bpy, params)

bar_count = int(params.get("bar_count", 6))
for i in range(bar_count):
    x = (i - bar_count / 2) * 1.1
    bpy.ops.mesh.primitive_cube_add(size=0.7, location=(x, 0, 0.5))
    bar = bpy.context.active_object
    bar.scale = (1.0, 1.0, 0.2)
    bar.keyframe_insert(data_path="scale", frame=1)
    bar.scale = (1.0, 1.0, 1.0 + (i % 4) * 0.6)
    bar.keyframe_insert(data_path="scale", frame=total_frames)

bpy.ops.object.light_add(type="AREA", location=(0, -5, 6))
bpy.context.active_object.data.energy = float(params.get("lighting_intensity", 150.0))

animate_camera(bpy, scene, params, total_frames)
bpy.ops.render.render(animation=True)
