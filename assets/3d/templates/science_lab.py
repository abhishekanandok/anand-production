"""Blender 3D Animated Science Lab / Holographic Observatory template."""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # type: ignore
from common_bpy import animate_camera, load_params, make_material, set_world_gradient, setup_scene_base

params = load_params()
scene, total_frames = setup_scene_base(bpy, params)
set_world_gradient(bpy, scene, (0.02, 0.035, 0.06, 1.0))

# Studio floor + sleek lab pedestal
bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, -1.2))
bpy.context.active_object.data.materials.append(
    make_material(bpy, "LabFloor", base_color=(0.07, 0.09, 0.14, 1.0), roughness=0.3, metallic=0.25)
)

bpy.ops.mesh.primitive_cylinder_add(radius=1.9, depth=0.65, location=(0, 0, -0.85))
pedestal = bpy.context.active_object
pedestal.data.materials.append(
    make_material(bpy, "Pedestal", base_color=(0.14, 0.18, 0.25, 1.0), roughness=0.35, metallic=0.6)
)

# Animated central energy core + 2 counter-rotating orbital hologram rings
core_mat = make_material(
    bpy, "CoreGlow", base_color=(0.2, 0.85, 1.0, 1.0), emission_color=(0.2, 0.85, 1.0, 1.0), emission_strength=4.5
)
bpy.ops.mesh.primitive_icosphere_add(subdivisions=2, radius=0.65, location=(0, 0, 0.85))
core = bpy.context.active_object
core.data.materials.append(core_mat)

ring_mat = make_material(
    bpy, "HoloRing", base_color=(1.0, 0.43, 0.35, 1.0), emission_color=(1.0, 0.43, 0.35, 1.0), emission_strength=3.5
)
rings = []
for idx, rot in enumerate(((0.55, 0.2, 0.0), (-0.55, 0.8, 0.3))):
    bpy.ops.mesh.primitive_torus_add(major_radius=1.45 + idx * 0.35, minor_radius=0.04, location=(0, 0, 0.85))
    r = bpy.context.active_object
    r.rotation_euler = rot
    r.data.materials.append(ring_mat)
    rings.append((r, rot, 1 if idx == 0 else -1))

for frame in range(1, total_frames + 1, 2):
    t = (frame - 1) / max(1, total_frames - 1)
    core.location = (0, 0, 0.85 + 0.14 * math.sin(t * math.pi * 4))
    core.rotation_euler = (0, t * math.pi * 2, t * math.pi * 1.5)
    core.keyframe_insert(data_path="location", frame=frame)
    core.keyframe_insert(data_path="rotation_euler", frame=frame)
    for r, base_rot, direction in rings:
        r.rotation_euler = (base_rot[0], base_rot[1] + direction * t * math.pi * 2.5, base_rot[2] + t * math.pi)
        r.keyframe_insert(data_path="rotation_euler", frame=frame)

bpy.ops.object.light_add(type="AREA", location=(3, -4, 4))
bpy.context.active_object.data.energy = float(params.get("lighting_intensity", 160.0))
bpy.ops.object.light_add(type="AREA", location=(-3, 3, 3))
rim = bpy.context.active_object
rim.data.energy = 110.0
rim.data.color = (0.25, 0.78, 1.0)

animate_camera(bpy, scene, params, total_frames, target_location=(0.0, 0.0, 0.65))
bpy.ops.render.render(animation=True)
