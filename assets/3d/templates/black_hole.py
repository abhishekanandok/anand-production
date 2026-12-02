"""Blender 3D Black Hole + Accretion Disk procedural template."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # type: ignore
from common_bpy import animate_camera, load_params, setup_scene_base

params = load_params()
scene, total_frames = setup_scene_base(bpy, params)

# Dark space world
world = bpy.data.worlds.new("SpaceWorld")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (0.004, 0.006, 0.015, 1.0)

# Event horizon sphere
bpy.ops.mesh.primitive_uv_sphere_add(radius=float(params.get("core_radius", 1.8)), location=(0, 0, 0))
bh = bpy.context.active_object
bh_mat = bpy.data.materials.new("EventHorizon")
bh_mat.use_nodes = True
bh_mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 0, 0, 1)
bh.data.materials.append(bh_mat)

# Glowing accretion disk torus
bpy.ops.mesh.primitive_torus_add(
    major_radius=float(params.get("disk_radius", 4.5)),
    minor_radius=0.35,
    location=(0, 0, 0),
)
disk = bpy.context.active_object
disk.scale = (1.0, 1.0, 0.12)
disk_mat = bpy.data.materials.new("AccretionDisk")
disk_mat.use_nodes = True
bsdf = disk_mat.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Emission Color"].default_value = (1.0, 0.45, 0.08, 1.0)
bsdf.inputs["Emission Strength"].default_value = float(params.get("lighting_intensity", 6.0))
disk.data.materials.append(disk_mat)

disk.rotation_euler = (0.15, 0.0, 0.0)
disk.keyframe_insert(data_path="rotation_euler", frame=1)
disk.rotation_euler = (0.15, 0.0, 6.28)
disk.keyframe_insert(data_path="rotation_euler", frame=total_frames)

animate_camera(bpy, scene, params, total_frames)
bpy.ops.render.render(animation=True)
