"""Shared Blender bpy helpers for parameterized Phase 6 3D templates."""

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

    fps = min(24, int(params.get("fps", 16)))
    duration = float(params.get("duration_seconds", 6))
    max_frames = int(params.get("max_frames", 48))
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


def animate_camera(bpy, scene, params: dict, total_frames: int) -> object:
    cam_data = bpy.data.cameras.new("StudioCam")
    cam_obj = bpy.data.objects.new("StudioCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    dist = float(params.get("camera_distance", 10.0))
    movement = (params.get("camera_movement") or "Orbit").lower()

    target = bpy.data.objects.new("CamTarget", None)
    target.location = (0.0, 0.0, 0.0)
    scene.collection.objects.link(target)
    constraint = cam_obj.constraints.new(type="TRACK_TO")
    constraint.target = target
    constraint.track_axis = "TRACK_NEGATIVE_Z"
    constraint.up_axis = "UP_Y"

    for frame in (1, total_frames):
        t = 0.0 if frame == 1 else 1.0
        if "orbit" in movement:
            angle = t * math.pi * 0.65
            cam_obj.location = (math.cos(angle) * dist, math.sin(angle) * dist, dist * 0.25)
        elif "push" in movement or "dolly" in movement:
            cur = dist * (1.0 - 0.35 * t)
            cam_obj.location = (0.0, -cur, cur * 0.25)
        elif "pull" in movement:
            cur = dist * (0.7 + 0.45 * t)
            cam_obj.location = (0.0, -cur, cur * 0.25)
        else:
            cam_obj.location = (-dist * 0.3 + dist * 0.6 * t, -dist, dist * 0.3)
        cam_obj.keyframe_insert(data_path="location", frame=frame)
    return cam_obj
