"""Blender 3D Space Environment (Animated Rotating Planet, Orbiting Moon & Rings)."""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # type: ignore
from common_bpy import animate_camera, load_params, make_material, set_world_gradient, setup_scene_base

params = load_params()
scene, total_frames = setup_scene_base(bpy, params)
set_world_gradient(bpy, scene, (0.005, 0.009, 0.024, 1.0))

# Rotating primary planet with rich ocean blue surface
bpy.ops.mesh.primitive_uv_sphere_add(
    segments=48, ring_count=24, radius=float(params.get("planet_radius", 2.4)), location=(0, 0, 0)
)
planet = bpy.context.active_object
planet.data.materials.append(
    make_material(bpy, "PlanetSurface", base_color=(0.14, 0.42, 0.88, 1.0), roughness=0.38, metallic=0.1)
)
planet.rotation_euler = (0.25, 0.0, 0.0)
planet.keyframe_insert(data_path="rotation_euler", frame=1)
planet.rotation_euler = (0.25, 0.0, math.pi * 1.4)
planet.keyframe_insert(data_path="rotation_euler", frame=total_frames)

# Glowing atmospheric halo shell
bpy.ops.mesh.primitive_uv_sphere_add(radius=float(params.get("planet_radius", 2.4)) * 1.08, location=(0, 0, 0))
atmo = bpy.context.active_object
atmo.data.materials.append(
    make_material(
        bpy,
        "Atmosphere",
        base_color=(0.25, 0.68, 1.0, 1.0),
        emission_color=(0.25, 0.68, 1.0, 1.0),
        emission_strength=1.1,
    )
)

# Animated planetary rings
if params.get("show_rings", True):
    bpy.ops.mesh.primitive_torus_add(major_radius=4.1, minor_radius=0.18, location=(0, 0, 0))
    ring = bpy.context.active_object
    ring.scale = (1.0, 1.0, 0.04)
    ring.rotation_euler = (0.22, 0.15, 0.0)
    ring.data.materials.append(
        make_material(
            bpy,
            "OrbitalRing",
            base_color=(1.0, 0.55, 0.35, 1.0),
            emission_color=(1.0, 0.52, 0.32, 1.0),
            emission_strength=1.8,
        )
    )
    ring.keyframe_insert(data_path="rotation_euler", frame=1)
    ring.rotation_euler = (0.22, 0.15, math.pi * 0.9)
    ring.keyframe_insert(data_path="rotation_euler", frame=total_frames)

# Orbiting moon animating around planet
bpy.ops.mesh.primitive_uv_sphere_add(radius=0.55, location=(4.8, 0, 0.35))
moon = bpy.context.active_object
moon.data.materials.append(make_material(bpy, "MoonSurface", base_color=(0.76, 0.78, 0.82, 1.0), roughness=0.75))
for f in range(1, total_frames + 1, 3):
    t = (f - 1) / max(1, total_frames - 1)
    ang = t * math.pi * 1.25
    moon.location = (math.cos(ang) * 4.8, math.sin(ang) * 4.8, 0.35 * math.sin(ang * 2))
    moon.keyframe_insert(data_path="location", frame=f)

# Starfield particles
star_mat = make_material(
    bpy, "StarGlow", base_color=(1, 1, 1, 1), emission_color=(0.9, 0.95, 1.0, 1.0), emission_strength=4.0
)
for i in range(18):
    ang = i * 0.85
    rad = 11.0 + (i % 4) * 2.5
    bpy.ops.mesh.primitive_uv_sphere_add(
        radius=0.06, location=(math.cos(ang) * rad, math.sin(ang) * rad, ((i % 7) - 3) * 1.8)
    )
    bpy.context.active_object.data.materials.append(star_mat)

bpy.ops.object.light_add(type="SUN", location=(9, -7, 6))
bpy.context.active_object.data.energy = float(params.get("lighting_intensity", 5.5))

animate_camera(bpy, scene, params, total_frames)
bpy.ops.render.render(animation=True)
