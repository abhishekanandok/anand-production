"""Blender 3D Historical Environment procedural template."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # type: ignore
from common_bpy import animate_camera, load_params, setup_scene_base

params = load_params()
scene, total_frames = setup_scene_base(bpy, params)

bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
for x in (-3.0, 0.0, 3.0):
    bpy.ops.mesh.primitive_cylinder_add(radius=0.45, depth=4.0, location=(x, 2.0, 2.0))

bpy.ops.object.light_add(type="SUN", location=(5, -5, 7))
bpy.context.active_object.data.energy = float(params.get("lighting_intensity", 3.5))

animate_camera(bpy, scene, params, total_frames)
bpy.ops.render.render(animation=True)
