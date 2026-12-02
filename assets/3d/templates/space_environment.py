"""Blender 3D Space Environment (Planet & Rings) procedural template."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # type: ignore
from common_bpy import animate_camera, load_params, setup_scene_base

params = load_params()
scene, total_frames = setup_scene_base(bpy, params)

bpy.ops.mesh.primitive_uv_sphere_add(radius=float(params.get("planet_radius", 2.5)), location=(0, 0, 0))
planet = bpy.context.active_object
mat = bpy.data.materials.new("PlanetSurface")
mat.use_nodes = True
mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.15, 0.35, 0.75, 1.0)
planet.data.materials.append(mat)

if params.get("show_rings", True):
    bpy.ops.mesh.primitive_torus_add(major_radius=4.2, minor_radius=0.25, location=(0, 0, 0))
    ring = bpy.context.active_object
    ring.scale = (1.0, 1.0, 0.04)

bpy.ops.object.light_add(type="SUN", location=(8, -6, 6))
bpy.context.active_object.data.energy = float(params.get("lighting_intensity", 4.0))

animate_camera(bpy, scene, params, total_frames)
bpy.ops.render.render(animation=True)
