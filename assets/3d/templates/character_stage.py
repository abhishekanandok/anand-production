"""Blender 3D Speaking Character Stage template (expressive articulated host + optional GLB)."""

import math
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
import bpy  # type: ignore
from common_bpy import animate_camera, load_params, make_material, set_world_gradient, setup_scene_base

params = load_params()
scene, total_frames = setup_scene_base(bpy, params)
set_world_gradient(bpy, scene, (0.025, 0.03, 0.055, 1.0))

# Illuminated dark studio floor + glowing coral/cyan accent halo ring
bpy.ops.mesh.primitive_cylinder_add(radius=6.5, depth=0.12, location=(0, 0, -0.06))
floor = bpy.context.active_object
floor.data.materials.append(
    make_material(bpy, "StageFloor", base_color=(0.06, 0.07, 0.11, 1.0), roughness=0.25, metallic=0.3)
)

bpy.ops.mesh.primitive_torus_add(major_radius=1.85, minor_radius=0.035, location=(0, 0, 0.02))
halo = bpy.context.active_object
halo.data.materials.append(
    make_material(
        bpy,
        "StageRing",
        base_color=(1.0, 0.43, 0.35, 1.0),
        emission_color=(1.0, 0.43, 0.35, 1.0),
        emission_strength=5.5,
    )
)

model_path = params.get("character_model_path")
if model_path and os.path.exists(model_path):
    if model_path.lower().endswith((".glb", ".gltf")):
        bpy.ops.import_scene.gltf(filepath=model_path)
else:
    # Build stylized expressive 3D speaking host with articulated jaw, blinking eyes, head nods, and hand gestures
    suit_mat = make_material(
        bpy, "HostSuit", base_color=(0.14, 0.17, 0.26, 1.0), roughness=0.42, metallic=0.18
    )
    accent_mat = make_material(
        bpy,
        "CoralTrim",
        base_color=(1.0, 0.43, 0.35, 1.0),
        emission_color=(1.0, 0.43, 0.35, 1.0),
        emission_strength=2.2,
    )
    skin_mat = make_material(
        bpy, "HostSkin", base_color=(0.94, 0.77, 0.66, 1.0), roughness=0.48
    )
    eye_mat = make_material(
        bpy,
        "EyeGlow",
        base_color=(0.12, 0.85, 0.98, 1.0),
        emission_color=(0.12, 0.85, 0.98, 1.0),
        emission_strength=3.0,
    )
    mouth_mat = make_material(
        bpy,
        "MouthInterior",
        base_color=(0.98, 0.48, 0.38, 1.0),
        emission_color=(0.98, 0.48, 0.38, 1.0),
        emission_strength=1.4,
    )

    # Torso root (subtle breathing + speech lean)
    bpy.ops.mesh.primitive_cylinder_add(radius=0.42, depth=1.05, location=(0, 0, 0.95))
    torso = bpy.context.active_object
    torso.scale = (1.15, 0.72, 1.0)
    torso.data.materials.append(suit_mat)

    # Glowing chest lapel accent
    bpy.ops.mesh.primitive_cube_add(size=0.14, location=(0.2, -0.32, 1.18))
    badge = bpy.context.active_object
    badge.scale = (1.2, 0.2, 0.35)
    badge.parent = torso
    badge.data.materials.append(accent_mat)

    # Head pivot for expressive speaking nods and turns
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.36, location=(0, 0, 1.78))
    head = bpy.context.active_object
    head.scale = (0.95, 0.92, 1.08)
    head.data.materials.append(skin_mat)

    # Visor / hair cap silhouette
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.38, location=(0, 0.04, 1.84))
    hair = bpy.context.active_object
    hair.scale = (0.98, 0.95, 0.88)
    hair.parent = head
    hair.data.materials.append(suit_mat)

    # Expressive eyes (with periodic blink scale keyframes)
    eyes = []
    for sx in (-0.13, 0.13):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.055, location=(sx, -0.31, 1.82))
        eye = bpy.context.active_object
        eye.scale = (1.0, 0.55, 1.0)
        eye.parent = head
        eye.data.materials.append(eye_mat)
        eyes.append(eye)

    # Articulated speaking jaw / mouth bar (animates with speech cadence)
    bpy.ops.mesh.primitive_cube_add(size=0.16, location=(0, -0.32, 1.63))
    jaw = bpy.context.active_object
    jaw.scale = (1.15, 0.4, 0.25)
    jaw.parent = head
    jaw.data.materials.append(mouth_mat)

    # Gesturing left and right hands / forearms
    left_arm = None
    right_arm = None
    for side, sx in (("L", -0.62), ("R", 0.62)):
        bpy.ops.mesh.primitive_cylinder_add(radius=0.11, depth=0.68, location=(sx, -0.08, 1.05))
        arm = bpy.context.active_object
        arm.data.materials.append(suit_mat)
        bpy.ops.mesh.primitive_uv_sphere_add(radius=0.11, location=(sx, -0.22, 0.72))
        hand = bpy.context.active_object
        hand.parent = arm
        hand.data.materials.append(skin_mat)
        if side == "L":
            left_arm = arm
        else:
            right_arm = arm

    # Keyframe natural speaking cadence, head nods, blinks, and hand gestures across all frames
    for frame in range(1, total_frames + 1, 2):
        t = frame / 24.0
        # Speech jaw open/close modulation (~4-5 Hz multi-harmonic cadence)
        jaw_open = max(0.18, abs(math.sin(t * 14.5) * 0.7 + math.sin(t * 8.3) * 0.45))
        jaw.scale = (1.15, 0.4, jaw_open * 0.85)
        jaw.keyframe_insert(data_path="scale", frame=frame)

        # Expressive head turns & conversational nods
        head.rotation_euler = (
            0.07 * math.sin(t * 3.1),
            0.05 * math.sin(t * 1.9),
            0.16 * math.sin(t * 1.4),
        )
        head.keyframe_insert(data_path="rotation_euler", frame=frame)

        # Subtle torso breathing
        torso.location = (0.0, 0.0, 0.95 + 0.025 * math.sin(t * 2.4))
        torso.keyframe_insert(data_path="location", frame=frame)

        # Conversational hand gestures
        if left_arm is not None:
            left_arm.rotation_euler = (
                -0.45 - 0.35 * math.sin(t * 3.4),
                0.15,
                0.18 * math.cos(t * 2.1),
            )
            left_arm.keyframe_insert(data_path="rotation_euler", frame=frame)
        if right_arm is not None:
            right_arm.rotation_euler = (
                -0.45 + 0.38 * math.cos(t * 3.8),
                -0.15,
                -0.18 * math.sin(t * 2.3),
            )
            right_arm.keyframe_insert(data_path="rotation_euler", frame=frame)

        # Periodic blink every ~2.5s
        blink_phase = frame % 58
        eye_z = 0.12 if blink_phase in (28, 29) else 1.0
        for eye in eyes:
            eye.scale = (1.0, 0.55, eye_z)
            eye.keyframe_insert(data_path="scale", frame=frame)

# Three-point cinema lighting: warm key + cool fill + coral rim
bpy.ops.object.light_add(type="AREA", location=(2.6, -3.5, 3.8))
key_light = bpy.context.active_object
key_light.data.energy = float(params.get("lighting_intensity", 180.0))
key_light.data.color = (1.0, 0.94, 0.88)

bpy.ops.object.light_add(type="AREA", location=(-3.2, -2.2, 2.8))
fill_light = bpy.context.active_object
fill_light.data.energy = 75.0
fill_light.data.color = (0.55, 0.78, 1.0)

bpy.ops.object.light_add(type="AREA", location=(0.0, 3.0, 3.2))
rim_light = bpy.context.active_object
rim_light.data.energy = 140.0
rim_light.data.color = (1.0, 0.45, 0.35)

# Frame chest-up speaking camera shot cleanly
params.setdefault("camera_distance", 4.2)
animate_camera(bpy, scene, params, total_frames, target_location=(0.0, 0.0, 1.48), z_height_factor=0.06)
bpy.ops.render.render(animation=True)
