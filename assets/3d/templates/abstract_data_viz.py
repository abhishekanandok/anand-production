"""Blender 3D Animated Data Visualization (Glowing 3D Metric Bars & Floor)."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # type: ignore
from common_bpy import animate_camera, load_params, make_material, set_world_gradient, setup_scene_base

params = load_params()
scene, total_frames = setup_scene_base(bpy, params)
set_world_gradient(bpy, scene, (0.02, 0.025, 0.045, 1.0))

bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
bpy.context.active_object.data.materials.append(
    make_material(bpy, "GridFloor", base_color=(0.06, 0.08, 0.12, 1.0), roughness=0.25, metallic=0.4)
)

palette = [
    (1.0, 0.43, 0.35, 1.0),
    (0.25, 0.72, 1.0, 1.0),
    (0.22, 0.85, 0.62, 1.0),
    (0.98, 0.72, 0.25, 1.0),
]

bar_count = int(params.get("bar_count", 6))
for i in range(bar_count):
    x = (i - (bar_count - 1) / 2) * 1.15
    col = palette[i % len(palette)]
    mat = make_material(bpy, f"BarMat{i}", base_color=col, emission_color=col, emission_strength=1.8, roughness=0.2)
    bpy.ops.mesh.primitive_cube_add(size=0.75, location=(x, 0, 0.38))
    bar = bpy.context.active_object
    bar.data.materials.append(mat)
    bar.scale = (1.0, 1.0, 0.15)
    bar.keyframe_insert(data_path="scale", frame=1)
    target_h = 1.1 + (i % 4) * 0.75
    bar.scale = (1.0, 1.0, target_h)
    bar.location = (x, 0, target_h * 0.38)
    bar.keyframe_insert(data_path="scale", frame=total_frames)
    bar.keyframe_insert(data_path="location", frame=total_frames)

bpy.ops.object.light_add(type="AREA", location=(0, -5, 6))
bpy.context.active_object.data.energy = float(params.get("lighting_intensity", 160.0))

animate_camera(bpy, scene, params, total_frames, target_location=(0.0, 0.0, 0.9))
bpy.ops.render.render(animation=True)
