"""Shared Blender bpy helpers for parameterized animated 3D templates."""

import json
import math
import sys


def load_params() -> dict:
    argv = sys.argv
    if "--" not in argv:
        return {}
    idx = argv.index("--") + 1
    if idx >= len(argv):
        return {}
    with open(argv[idx], "r", encoding="utf-8") as fh:
        return json.load(fh)


def setup_scene_base(bpy, params: dict) -> tuple[object, int]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    fps = min(24, int(params.get("fps", 24)))
    duration = float(params.get("duration_seconds", 6))
    max_frames = int(params.get("max_frames", 72))
    total_frames = min(max_frames, max(24, int(fps * duration)))
    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = total_frames

    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = int(params.get("render_samples", 8))

    aspect = params.get("aspect_ratio", "16:9")
    if aspect == "9:16":
        scene.render.resolution_x, scene.render.resolution_y = 720, 1280
    elif aspect == "1:1":
        scene.render.resolution_x, scene.render.resolution_y = 720, 720
    else:
        scene.render.resolution_x, scene.render.resolution_y = 1280, 720

    if hasattr(scene.render.image_settings, "media_type"):
        scene.render.image_settings.media_type = "VIDEO"
    else:
        scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.filepath = params["output_path"]
    return scene, total_frames


def set_world_gradient(bpy, scene, color: tuple[float, float, float, float]) -> None:
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = color
        bg.inputs[1].default_value = 1.0


def make_material(
    bpy,
    name: str,
    *,
    base_color: tuple[float, float, float, float] = (0.8, 0.8, 0.8, 1.0),
    roughness: float = 0.4,
    metallic: float = 0.0,
    emission_color: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = base_color
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        if emission_color is not None and "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = emission_color
            bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def animate_camera(
    bpy,
    scene,
    params: dict,
    total_frames: int,
    *,
    target_location: tuple[float, float, float] = (0.0, 0.0, 0.0),
    z_height_factor: float = 0.25,
) -> object:
    cam_data = bpy.data.cameras.new("StudioCam")
    cam_data.lens = float(params.get("camera_lens", 38.0))
    cam_obj = bpy.data.objects.new("StudioCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    dist = float(params.get("camera_distance", 10.0))
    movement = (params.get("camera_movement") or "Orbit").lower()

    target = bpy.data.objects.new("CamTarget", None)
    target.location = target_location
    scene.collection.objects.link(target)
    constraint = cam_obj.constraints.new(type="TRACK_TO")
    constraint.target = target
    constraint.track_axis = "TRACK_NEGATIVE_Z"
    constraint.up_axis = "UP_Y"

    steps = (1, max(2, total_frames // 2), total_frames)
    for frame in steps:
        t = (frame - 1) / max(1, total_frames - 1)
        if "orbit" in movement:
            angle = -math.pi * 0.65 + t * math.pi * 0.45
            cam_obj.location = (
                math.cos(angle) * dist,
                math.sin(angle) * dist,
                target_location[2] + dist * z_height_factor,
            )
        elif "push" in movement or "dolly" in movement or "zoom" in movement:
            cur = dist * (1.0 - 0.32 * t)
            cam_obj.location = (
                dist * 0.12 * (1.0 - t),
                -cur,
                target_location[2] + cur * z_height_factor,
            )
        elif "pull" in movement:
            cur = dist * (0.72 + 0.42 * t)
            cam_obj.location = (0.0, -cur, target_location[2] + cur * z_height_factor)
        else:
            cam_obj.location = (
                -dist * 0.28 + dist * 0.56 * t,
                -dist,
                target_location[2] + dist * z_height_factor,
            )
        cam_obj.keyframe_insert(data_path="location", frame=frame)
    return cam_obj
