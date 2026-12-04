"""Blender 3D Historical Environment (Warm Monumental Colonnade & Torchlight)."""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # type: ignore
from common_bpy import animate_camera, load_params, make_material, set_world_gradient, setup_scene_base

params = load_params()
scene, total_frames = setup_scene_base(bpy, params)
set_world_gradient(bpy, scene, (0.04, 0.025, 0.015, 1.0))

stone_mat = make_material(bpy, "WarmStone", base_color=(0.74, 0.62, 0.46, 1.0), roughness=0.78)
gold_mat = make_material(
    bpy, "AmberEmber", base_color=(1.0, 0.58, 0.18, 1.0), emission_color=(1.0, 0.55, 0.15, 1.0), emission_strength=4.5
)

bpy.ops.mesh.primitive_plane_add(size=24, location=(0, 0, 0))
bpy.context.active_object.data.materials.append(
    make_material(bpy, "StoneFloor", base_color=(0.24, 0.2, 0.16, 1.0), roughness=0.65)
)

# Classical stone columns + animated glowing embers drifting upward
for x in (-3.2, 0.0, 3.2):
    bpy.ops.mesh.primitive_cylinder_add(radius=0.45, depth=4.4, location=(x, 1.8, 2.2))
    bpy.context.active_object.data.materials.append(stone_mat)
    bpy.ops.mesh.primitive_cube_add(size=1.15, location=(x, 1.8, 0.25))
    plinth = bpy.context.active_object
    plinth.scale = (1.0, 1.0, 0.45)
    plinth.data.materials.append(stone_mat)

embers = []
for i in range(10):
    ex = -3.0 + (i % 5) * 1.5
    ey = -0.8 + (i // 5) * 1.8
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.06, location=(ex, ey, 0.5))
    emb = bpy.context.active_object
    emb.data.materials.append(gold_mat)
    embers.append((emb, ex, ey, i * 0.4))

for frame in range(1, total_frames + 1, 2):
    t = (frame - 1) / max(1, total_frames - 1)
    for emb, ex, ey, phase in embers:
        emb.location = (ex + 0.18 * math.sin(t * 6.0 + phase), ey, 0.4 + ((t * 3.0 + phase) % 3.2))
        emb.keyframe_insert(data_path="location", frame=frame)

bpy.ops.object.light_add(type="SUN", location=(5, -6, 6))
sun = bpy.context.active_object
sun.data.energy = float(params.get("lighting_intensity", 4.5))
sun.data.color = (1.0, 0.85, 0.65)

animate_camera(bpy, scene, params, total_frames, target_location=(0.0, 1.2, 1.8), z_height_factor=0.14)
bpy.ops.render.render(animation=True)
