"""Blender 3D Science Lab / Observatory procedural template."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # type: ignore
from common_bpy import animate_camera, load_params, setup_scene_base

params = load_params()
scene, total_frames = setup_scene_base(bpy, params)

bpy.ops.mesh.primitive_plane_add(size=18, location=(0, 0, -1.2))
bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0, 0, 0))
console = bpy.context.active_object
console.scale = (1.6, 0.8, 0.5)

bpy.ops.object.light_add(type="AREA", location=(0, -3, 4))
bpy.context.active_object.data.energy = float(params.get("lighting_intensity", 120.0))

animate_camera(bpy, scene, params, total_frames)
bpy.ops.render.render(animation=True)
