"""Blender 3D Character Stage template (supports imported GLB/BLEND characters)."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # type: ignore
from common_bpy import animate_camera, load_params, setup_scene_base

params = load_params()
scene, total_frames = setup_scene_base(bpy, params)

bpy.ops.mesh.primitive_plane_add(size=14, location=(0, 0, 0))
model_path = params.get("character_model_path")
if model_path and os.path.exists(model_path):
    if model_path.lower().endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=model_path)
else:
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.6, location=(0, 0, 1.5))

bpy.ops.object.light_add(type="AREA", location=(2, -4, 4))
bpy.context.active_object.data.energy = float(params.get("lighting_intensity", 120.0))

animate_camera(bpy, scene, params, total_frames)
bpy.ops.render.render(animation=True)
