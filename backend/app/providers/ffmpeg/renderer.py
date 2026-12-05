"""Safe FFmpeg video rendering, audio mixing, and automated QA verification."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from app.config import Settings
from app.core.exceptions import ProviderExecutionError, StudioError
from app.core.subprocess_utils import run_subprocess
from app.schemas.render import QACheckResult


@dataclass
class RenderSceneInput:
    scene_id: str
    order_index: int
    duration_seconds: float
    visual_path: Path | None
    is_video: bool
    camera_movement: str
    # Optional FFmpeg filter chain appended after scaling (colour grade, vignette, grain).
    finishing: str = ""


# Smoothstep ease-in-out on progress p=on/frames, so camera moves start and land gently
# instead of the linear, mechanical drift that reads as "a slideshow".
_EASE = "(3*pow(on/{frames},2)-2*pow(on/{frames},3))"

_KEN_BURNS_PRESETS: dict[str, tuple[str, str, str]] = {
    "push_in": (
        "1.0+0.32*" + _EASE,
        "iw/2-(iw/zoom/2)",
        "ih/2-(ih/zoom/2)",
    ),
    "pull_out": (
        "1.32-0.32*" + _EASE,
        "iw/2-(iw/zoom/2)",
        "ih/2-(ih/zoom/2)",
    ),
    "pan": (
        "1.22",
        "(iw-iw/zoom)*" + _EASE,
        "ih/2-(ih/zoom/2)",
    ),
    "tilt": (
        "1.22",
        "iw/2-(iw/zoom/2)",
        "(ih-ih/zoom)*" + _EASE,
    ),
    "drift": (
        "1.06+0.22*" + _EASE,
        "(iw-iw/zoom)*(0.15+0.70*" + _EASE + ")",
        "(ih-ih/zoom)*(0.20+0.60*" + _EASE + ")",
    ),
}

# Colour grades for the cinematic finishing pass (pure FFmpeg filters, no LUT files needed).
GRADE_FILTERS: dict[str, str] = {
    "none": "",
    "warm_documentary": (
        "colorbalance=rs=0.05:gs=0.01:bs=-0.06:rm=0.04:bm=-0.05:rh=0.03:bh=-0.04,"
        "eq=contrast=1.08:saturation=0.9:gamma=0.97"
    ),
    "teal_orange": (
        "colorbalance=rs=-0.07:bs=0.09:rm=0.02:bm=0.02:rh=0.08:bh=-0.08,"
        "eq=contrast=1.1:saturation=1.1"
    ),
    "noir_mono": "hue=s=0,eq=contrast=1.25:brightness=-0.02",
    "vintage_film": "curves=preset=vintage,eq=saturation=0.85:contrast=1.04",
    "clean_natural": "eq=contrast=1.04:saturation=1.05",
    "neon_night": "colorbalance=rs=0.04:bs=0.1,eq=contrast=1.12:saturation=1.3",
    "cold_thriller": "colorbalance=rs=-0.05:gs=0.02:bs=0.08,eq=contrast=1.12:saturation=0.8",
}


def build_finishing_filter(
    *, grade_preset: str = "none", grain_strength: int = 0, vignette: bool = True
) -> str:
    """Cinematic finishing chain: colour grade -> vignette -> temporal film grain."""
    parts: list[str] = []
    grade = GRADE_FILTERS.get((grade_preset or "none").strip().lower(), "")
    if grade:
        parts.append(grade)
    if vignette:
        parts.append("vignette=angle=PI/5")
    if grain_strength > 0:
        parts.append(f"noise=alls={int(grain_strength)}:allf=t+u")
    return ",".join(parts)


def _cover_scale(width: int, height: int, fps: int) -> str:
    """Fill the frame (crop overflow) instead of letterboxing with black bars."""
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1,fps={fps}"
    )


def _with_finishing(vf: str, finishing: str) -> str:
    return f"{vf},{finishing}" if finishing else vf


_XFADE_TRANSITIONS: dict[str, str] = {
    "crossfade": "fade",
    "dissolve": "dissolve",
    "fade": "fade",
    "dip_to_black": "fadeblack",
    "fade_to_black": "fadeblack",
    "flash_white": "fadewhite",
    "flash": "fadewhite",
    "whip_pan": "smoothleft",
    "slide": "slideleft",
    "wipe": "wipeleft",
    "zoom_in": "zoomin",
    "glitch_cut": "pixelize",
    "circle_reveal": "circleopen",
    "blur_dissolve": "hblur",
}

# Fast, punchy transitions should be short; dissolves can breathe.
_FAST_TRANSITIONS = frozenset({"whip_pan", "glitch_cut", "flash_white", "flash", "zoom_in"})


def transition_overlap(
    name: str, prev_dur: float, next_dur: float, transition_duration: float = 0.45
) -> float:
    """Seconds two neighbouring segments overlap for a given transition."""
    raw = (name or "crossfade").strip().lower().replace("-", "_").replace(" ", "_")
    if raw == "cut":
        return 0.04
    t_dur = max(0.1, min(1.0, float(transition_duration)))
    td = min(t_dur, max(0.05, prev_dur * 0.35), max(0.05, next_dur * 0.35))
    if raw in _FAST_TRANSITIONS:
        td = min(td, 0.28)
    return td


def build_xfade_filter_graph(
    *,
    segment_durations: list[float],
    transitions: list[str],
    fps: int = 30,
    transition_duration: float = 0.45,
    overlaps: list[float] | None = None,
) -> tuple[str, float]:
    """Build an FFmpeg xfade filter chain across 2+ segments. Returns (filter_complex, total_duration)."""
    if len(segment_durations) < 2:
        return "", float(sum(segment_durations))

    durs = [max(0.5, float(d)) for d in segment_durations]
    t_dur = max(0.1, min(1.0, float(transition_duration)))
    chains: list[str] = []
    # Normalize all segment timebases cleanly so xfade never drifts
    for idx in range(len(durs)):
        chains.append(f"[{idx}:v]settb=AVTB,fps={fps}[v{idx}]")

    prev_label = "[v0]"
    elapsed = durs[0]
    for idx in range(1, len(durs)):
        raw_t = (
            (transitions[idx - 1] if idx - 1 < len(transitions) else "crossfade").strip().lower()
        )
        raw_t = raw_t.replace("-", "_").replace(" ", "_")
        xfade_name = "fade" if raw_t == "cut" else _XFADE_TRANSITIONS.get(raw_t, "fade")
        if overlaps is not None and idx - 1 < len(overlaps):
            step_td = max(0.02, float(overlaps[idx - 1]))
        else:
            step_td = transition_overlap(raw_t, durs[idx - 1], durs[idx], t_dur)
        offset = max(0.0, elapsed - step_td)
        out_label = "[vxout]" if idx == len(durs) - 1 else f"[vx{idx}]"
        chains.append(
            f"{prev_label}[v{idx}]xfade=transition={xfade_name}:duration={step_td:.3f}:offset={offset:.3f}{out_label}"
        )
        prev_label = out_label
        elapsed = offset + durs[idx]

    return ";".join(chains), elapsed


def build_ken_burns_filter(
    *,
    camera_movement: str,
    width: int,
    height: int,
    fps: int,
    duration_seconds: float,
) -> tuple[str, bool]:
    """Return (vf_filter_string, uses_zoompan) for image-to-motion rendering."""
    normalized = (camera_movement or "Slow push-in").strip().lower()
    if normalized == "static":
        return _cover_scale(width, height, fps), False

    preset_key = "push_in"
    if any(k in normalized for k in ("pull", "wide", "establish")):
        preset_key = "pull_out"
    elif "pan" in normalized:
        preset_key = "pan"
    elif "tilt" in normalized:
        preset_key = "tilt"
    elif any(k in normalized for k in ("orbit", "aerial", "fly", "tracking")):
        preset_key = "drift"

    frames = max(1, int(round(max(0.5, duration_seconds) * fps)))
    z_tpl, x_tpl, y_tpl = _KEN_BURNS_PRESETS[preset_key]
    z_expr = z_tpl.format(frames=frames)
    x_expr = x_tpl.format(frames=frames)
    y_expr = y_tpl.format(frames=frames)
    # 3x oversampling keeps zoompan's integer crop offsets sub-pixel at output size (no jitter).
    up_w, up_h = width * 3, height * 3
    vf = (
        f"scale={up_w}:{up_h}:force_original_aspect_ratio=increase,"
        f"crop={up_w}:{up_h},setsar=1,"
        f"zoompan=z='{z_expr}':x='{x_expr}':y='{y_expr}':d={frames}:s={width}x{height}:fps={fps}"
    )
    return vf, True


class FFmpegEngineProtocol(Protocol):
    def check_installed(self) -> tuple[str, str]: ...

    async def render_scene_segment(
        self,
        *,
        scene: RenderSceneInput,
        output_path: Path,
        width: int,
        height: int,
        fps: int,
        crf: int,
        cancel_check: Any = None,
    ) -> Path: ...

    async def compose_final_video(
        self,
        *,
        scene_segments: list[Path],
        dialogue_audio_paths: list[tuple[Path, float]],
        subtitle_path: Path | None,
        output_path: Path,
        width: int,
        height: int,
        fps: int,
        crf: int,
        normalize_audio: bool,
        fade_audio_seconds: float,
        cancel_check: Any = None,
        scene_transitions: list[str] | None = None,
        scene_durations: list[float] | None = None,
        background_music_path: Path | None = None,
        duck_background_music: bool = True,
        sfx_tracks: list[tuple[Path, float]] | None = None,
        transition_duration: float = 0.45,
        transition_overlaps: list[float] | None = None,
    ) -> Path: ...

    async def run_qa_checks(
        self,
        *,
        output_path: Path,
        expected_width: int,
        expected_height: int,
        expected_aspect_ratio: str,
        min_duration_seconds: float,
        scene_segments: list[Path],
        subtitle_path: Path | None,
    ) -> tuple[bool, float, list[QACheckResult]]: ...


# Streaming delivery targets (YouTube, Shorts, Reels, TikTok): about -14 LUFS integrated with
# true peak at or below -1 dBTP. Figures as measured and documented by kajisho5/ffmpeg-skill
# (MIT), docs/use-cases/platforms.md and references/gotchas.md#loudness-and-ambience.
DELIVERY_LUFS = -14.0
DELIVERY_TRUE_PEAK = -1.0
_LOUDNESS_TOLERANCE_LU = 1.5


def parse_ebur128_summary(stderr: str) -> tuple[float | None, float | None]:
    """(integrated LUFS, true peak dBTP) from the summary ffmpeg's ebur128 filter prints."""
    tail = stderr[stderr.rfind("Summary:") :] if "Summary:" in stderr else stderr
    i_match = re.search(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", tail)
    p_match = re.search(r"Peak:\s*(-?(?:\d+(?:\.\d+)?|inf))\s*dBFS", tail)
    lufs = float(i_match.group(1)) if i_match else None
    peak = None
    if p_match and p_match.group(1) not in ("-inf", "inf"):
        peak = float(p_match.group(1))
    return lufs, peak


class SubprocessFFmpegEngine:
    """Executes FFmpeg and FFprobe via parameterized subprocesses without shell=True."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def check_installed(self) -> tuple[str, str]:
        ffmpeg_cmd = (self._settings.ffmpeg_executable or "ffmpeg").strip()
        ffmpeg_exe = shutil.which(ffmpeg_cmd)
        ffprobe_exe = shutil.which("ffprobe") or ffmpeg_exe
        if not ffmpeg_exe:
            raise StudioError(
                "FFmpeg is not installed or FFMPEG_EXECUTABLE is not configured.",
                code="FFMPEG_NOT_INSTALLED",
                status_code=503,
                recovery_hint="Install FFmpeg and add it to PATH or set FFMPEG_EXECUTABLE in .env.",
            )
        assert ffprobe_exe is not None
        return ffmpeg_exe, ffprobe_exe

    async def _run_cmd(self, args: list[str], timeout: int = 300) -> tuple[int, bytes, bytes]:
        return await run_subprocess(
            args,
            timeout=timeout,
            timeout_code="FFMPEG_TIMEOUT",
            timeout_label="FFmpeg command",
        )

    async def render_scene_segment(
        self,
        *,
        scene: RenderSceneInput,
        output_path: Path,
        width: int,
        height: int,
        fps: int,
        crf: int,
        cancel_check: Any = None,
    ) -> Path:
        ffmpeg_exe, _ = self.check_installed()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        dur = max(0.5, scene.duration_seconds)

        vf = _with_finishing(_cover_scale(width, height, fps), scene.finishing)

        if scene.visual_path and scene.visual_path.exists():
            if scene.is_video:
                args = [
                    ffmpeg_exe,
                    "-y",
                    "-stream_loop",
                    "-1",
                    "-i",
                    str(scene.visual_path),
                    "-t",
                    str(dur),
                    "-vf",
                    vf,
                    "-an",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    str(crf),
                    "-pix_fmt",
                    "yuv420p",
                    str(output_path),
                ]
            else:
                img_vf, uses_zoompan = build_ken_burns_filter(
                    camera_movement=scene.camera_movement,
                    width=width,
                    height=height,
                    fps=fps,
                    duration_seconds=dur,
                )
                args = [ffmpeg_exe, "-y"]
                if not uses_zoompan:
                    args.extend(["-loop", "1"])
                args.extend(
                    [
                        "-i",
                        str(scene.visual_path),
                        "-t",
                        str(dur),
                        "-vf",
                        _with_finishing(img_vf, scene.finishing),
                        "-c:v",
                        "libx264",
                        "-preset",
                        "medium",
                        "-crf",
                        str(crf),
                        "-pix_fmt",
                        "yuv420p",
                        str(output_path),
                    ]
                )
        else:
            # Dark studio backdrop segment when a scene has no visual asset yet
            args = [
                ffmpeg_exe,
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c=#0d121d:s={width}x{height}:r={fps}:d={dur}",
                "-c:v",
                "libx264",
                "-crf",
                str(crf),
                "-pix_fmt",
                "yuv420p",
                str(output_path),
            ]

        rc, _out, err = await self._run_cmd(args)
        if rc != 0 or not output_path.exists():
            raise ProviderExecutionError(
                f"FFmpeg scene render failed: {err.decode('utf-8', errors='ignore')[-300:]}",
                code="RENDER_FAILED",
                status_code=502,
            )
        return output_path

    async def compose_final_video(
        self,
        *,
        scene_segments: list[Path],
        dialogue_audio_paths: list[tuple[Path, float]],
        subtitle_path: Path | None,
        output_path: Path,
        width: int,
        height: int,
        fps: int,
        crf: int,
        normalize_audio: bool,
        fade_audio_seconds: float,
        cancel_check: Any = None,
        scene_transitions: list[str] | None = None,
        scene_durations: list[float] | None = None,
        background_music_path: Path | None = None,
        duck_background_music: bool = True,
        sfx_tracks: list[tuple[Path, float]] | None = None,
        transition_duration: float = 0.45,
        transition_overlaps: list[float] | None = None,
        music_offset: float = 0.0,
    ) -> Path:
        ffmpeg_exe, _ = self.check_installed()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        work_dir = output_path.parent

        merged_video = work_dir / f"{output_path.stem}_video_only.mp4"
        transitions = list(scene_transitions or [])
        durations = list(scene_durations or [])
        use_xfade = (
            len(scene_segments) >= 2
            and len(durations) == len(scene_segments)
            and any(
                (t or "crossfade").strip().lower() != "cut"
                for t in transitions[:-1] or ["crossfade"]
            )
        )

        if use_xfade:
            xfade_graph, expected_total_dur = build_xfade_filter_graph(
                segment_durations=durations,
                transitions=transitions,
                fps=fps,
                transition_duration=transition_duration,
                overlaps=transition_overlaps,
            )
            seg_inputs: list[str] = []
            for seg in scene_segments:
                seg_inputs.extend(["-i", str(seg)])
            rc, _o, err = await self._run_cmd(
                [
                    ffmpeg_exe,
                    "-y",
                    *seg_inputs,
                    "-filter_complex",
                    xfade_graph,
                    "-map",
                    "[vxout]",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    str(crf),
                    "-pix_fmt",
                    "yuv420p",
                    str(merged_video),
                ]
            )
        else:
            expected_total_dur = max(
                1.0, float(sum(durations)) if durations else float(len(scene_segments))
            )
            concat_txt = work_dir / f"{output_path.stem}_scenes.txt"
            concat_txt.write_text(
                "\n".join(f"file '{p.resolve().as_posix()}'" for p in scene_segments),
                encoding="utf-8",
            )
            rc, _o, err = await self._run_cmd(
                [
                    ffmpeg_exe,
                    "-y",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_txt),
                    "-c",
                    "copy",
                    str(merged_video),
                ]
            )
        if rc != 0:
            raise ProviderExecutionError(
                f"FFmpeg scene composition failed: {err.decode('utf-8', errors='ignore')[-300:]}",
                code="RENDER_FAILED",
                status_code=502,
            )

        # Build audio track (dialogue concat + optional ducked music + optional SFX + full-duration pad)
        total_dur = max(1.0, expected_total_dur)
        audio_track = work_dir / f"{output_path.stem}_audio.m4a"
        existing_audio = [(p, pause) for p, pause in dialogue_audio_paths if p.exists()]
        has_music = bool(background_music_path and background_music_path.exists())
        existing_sfx = [(p, max(0.0, off)) for p, off in (sfx_tracks or []) if p.exists()]

        if existing_audio or has_music or existing_sfx:
            audio_inputs: list[str] = []
            filter_parts: list[str] = []
            in_idx = 0
            mix_labels: list[str] = []

            if existing_audio:
                for d_idx, (clip_path, pause_sec) in enumerate(existing_audio):
                    audio_inputs.extend(["-i", str(clip_path)])
                    pad_s = max(0.05, float(pause_sec))
                    filter_parts.append(
                        f"[{in_idx}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur={pad_s:.3f}[da{d_idx}]"
                    )
                    in_idx += 1
                concat_inputs = "".join(f"[da{d_idx}]" for d_idx in range(len(existing_audio)))
                filter_parts.append(
                    f"{concat_inputs}concat=n={len(existing_audio)}:v=0:a=1[voice_raw]"
                )
                post_voice: list[str] = []
                if normalize_audio:
                    post_voice.append("loudnorm=I=-16:TP=-1.5:LRA=11")
                if fade_audio_seconds > 0:
                    post_voice.append(f"afade=t=in:st=0:d={fade_audio_seconds}")
                if post_voice:
                    filter_parts.append(f"[voice_raw]{','.join(post_voice)}[voice_norm]")
                else:
                    filter_parts.append("[voice_raw]anull[voice_norm]")
                filter_parts.append(f"[voice_norm]apad=whole_dur={total_dur:.3f}[voice_full]")
                if has_music and duck_background_music:
                    filter_parts.append("[voice_full]asplit=2[voice_mix][voice_sc]")
                    mix_labels.append("[voice_mix]")
                else:
                    mix_labels.append("[voice_full]")

            if has_music and background_music_path is not None:
                audio_inputs.extend(["-stream_loop", "-1", "-i", str(background_music_path)])
                filter_parts.append(
                    f"[{in_idx}:a]aresample=44100,aformat=channel_layouts=stereo,atrim={max(0.0, music_offset):.3f}:{max(0.0, music_offset) + total_dur:.3f},asetpts=PTS-STARTPTS,volume=0.22,afade=t=out:st={max(0.0, total_dur - 2.5):.3f}:d=2.5[bgm_base]"
                )
                in_idx += 1
                if existing_audio and duck_background_music:
                    filter_parts.append(
                        "[bgm_base][voice_sc]sidechaincompress=threshold=0.03:ratio=8:attack=200:release=800[bgm_ducked]"
                    )
                    mix_labels.append("[bgm_ducked]")
                else:
                    mix_labels.append("[bgm_base]")

            for s_idx, (sfx_path, offset_sec) in enumerate(existing_sfx):
                audio_inputs.extend(["-i", str(sfx_path)])
                delay_ms = max(0, int(round(offset_sec * 1000)))
                filter_parts.append(
                    f"[{in_idx}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={delay_ms}|{delay_ms},volume=0.55[sfx{s_idx}]"
                )
                mix_labels.append(f"[sfx{s_idx}]")
                in_idx += 1

            # Delivery loudness on the FINAL mix (voice + music + SFX): a normalised voice can
            # still clip once music and effects are added, so the mix is normalised to the
            # streaming target and true-peak limited.
            master = (
                f",loudnorm=I={DELIVERY_LUFS}:TP={DELIVERY_TRUE_PEAK}:LRA=11,"
                f"alimiter=limit={10 ** (DELIVERY_TRUE_PEAK / 20):.3f}:level=disabled"
                if normalize_audio
                else ""
            )
            if len(mix_labels) == 1:
                filter_parts.append(
                    f"{mix_labels[0]}atrim=0:{total_dur:.3f}{master}[aout]"
                )
            else:
                filter_parts.append(
                    f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:normalize=0,atrim=0:{total_dur:.3f}{master}[aout]"
                )

            rc_a, _oa, err_a = await self._run_cmd(
                [
                    ffmpeg_exe,
                    "-y",
                    *audio_inputs,
                    "-filter_complex",
                    ";".join(filter_parts),
                    "-map",
                    "[aout]",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    str(audio_track),
                ]
            )
            if rc_a != 0:
                raise ProviderExecutionError(
                    f"FFmpeg audio mix failed: {err_a.decode('utf-8', errors='ignore')[-300:]}",
                    code="AUDIO_MIX_FAILED",
                    status_code=502,
                )
        else:
            await self._run_cmd(
                [
                    ffmpeg_exe,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=44100",
                    "-t",
                    f"{total_dur:.3f}",
                    "-c:a",
                    "aac",
                    str(audio_track),
                ]
            )

        sub_args: list[str] = []
        if subtitle_path and subtitle_path.exists():
            escaped = subtitle_path.resolve().as_posix().replace(":", "\\:")
            sub_args = [
                "-vf",
                f"ass='{escaped}'" if subtitle_path.suffix == ".ass" else f"subtitles='{escaped}'",
            ]

        final_args = [
            ffmpeg_exe,
            "-y",
            "-i",
            str(merged_video),
            "-i",
            str(audio_track),
            *sub_args,
            "-af",
            "apad",
            "-c:v",
            "libx264",
            "-crf",
            str(crf),
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(output_path),
        ]
        rc_f, _of, err_f = await self._run_cmd(final_args)
        if rc_f != 0 or not output_path.exists():
            raise ProviderExecutionError(
                f"FFmpeg final compose failed: {err_f.decode('utf-8', errors='ignore')[-300:]}",
                code="RENDER_FAILED",
                status_code=502,
            )
        return output_path

    async def run_qa_checks(
        self,
        *,
        output_path: Path,
        expected_width: int,
        expected_height: int,
        expected_aspect_ratio: str,
        min_duration_seconds: float,
        scene_segments: list[Path],
        subtitle_path: Path | None,
    ) -> tuple[bool, float, list[QACheckResult]]:
        _, ffprobe_exe = self.check_installed()
        checks: list[QACheckResult] = []
        exists = output_path.exists() and output_path.stat().st_size > 0
        checks.append(
            QACheckResult(
                name="output_file_exists",
                passed=exists,
                detail="Output MP4 exists and is non-empty." if exists else "Output file missing.",
            )
        )
        missing_scenes = [str(p) for p in scene_segments if not p.exists() or p.stat().st_size == 0]
        checks.append(
            QACheckResult(
                name="scene_segments_present",
                passed=len(missing_scenes) == 0,
                detail="All scene intermediate files verified."
                if not missing_scenes
                else f"Missing segments: {missing_scenes}",
            )
        )

        duration = 0.0
        has_video = False
        has_audio = False
        res_ok = False
        ar_ok = False

        if exists:
            rc, out, _ = await self._run_cmd(
                [
                    ffprobe_exe,
                    "-v",
                    "quiet",
                    "-print_format",
                    "json",
                    "-show_format",
                    "-show_streams",
                    str(output_path),
                ]
            )
            if rc == 0 and out:
                info = json.loads(out.decode("utf-8"))
                duration = float((info.get("format") or {}).get("duration") or 0.0)
                streams = info.get("streams") or []
                v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
                a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
                has_video = v_stream is not None
                has_audio = a_stream is not None
                if v_stream:
                    w = int(v_stream.get("width") or 0)
                    h = int(v_stream.get("height") or 0)
                    res_ok = w == expected_width and h == expected_height
                    ratio = round(w / max(1, h), 2)
                    exp_ratio = round(expected_width / max(1, expected_height), 2)
                    ar_ok = abs(ratio - exp_ratio) <= 0.05

        checks.extend(
            [
                QACheckResult(
                    name="duration_valid",
                    passed=duration >= max(0.5, min_duration_seconds * 0.5),
                    detail=f"Duration {duration:.2f}s (min expected {min_duration_seconds:.2f}s)",
                ),
                QACheckResult(
                    name="video_stream_exists",
                    passed=has_video,
                    detail="H.264 video stream present." if has_video else "Missing video stream.",
                ),
                QACheckResult(
                    name="audio_stream_exists",
                    passed=has_audio,
                    detail="AAC audio stream present." if has_audio else "Missing audio stream.",
                ),
                QACheckResult(
                    name="resolution_matches",
                    passed=res_ok,
                    detail=f"Expected {expected_width}x{expected_height}.",
                ),
                QACheckResult(
                    name="aspect_ratio_matches",
                    passed=ar_ok,
                    detail=f"Expected {expected_aspect_ratio}.",
                ),
                QACheckResult(
                    name="subtitle_file_valid",
                    passed=subtitle_path is None
                    or (subtitle_path.exists() and subtitle_path.stat().st_size > 0),
                    detail="Subtitle file verified." if subtitle_path else "Subtitles disabled.",
                ),
            ]
        )

        all_passed = all(c.passed for c in checks)
        if exists and has_audio:
            # Measured on the file we wrote (advisory: reported, does not fail the export).
            checks.append(await self._loudness_check(output_path))
        return all_passed, duration, checks

    async def _loudness_check(self, output_path: Path) -> QACheckResult:
        ffmpeg_exe, _ = self.check_installed()
        rc, _o, err = await self._run_cmd(
            [
                ffmpeg_exe,
                "-hide_banner",
                "-nostats",
                "-i",
                str(output_path),
                "-map",
                "0:a:0",
                "-af",
                "ebur128=peak=true",
                "-f",
                "null",
                "-",
            ]
        )
        lufs, peak = parse_ebur128_summary(err.decode("utf-8", errors="ignore"))
        if rc != 0 or lufs is None:
            return QACheckResult(
                name="loudness_streaming_target",
                passed=False,
                detail="Could not measure loudness (advisory).",
            )
        ok = abs(lufs - DELIVERY_LUFS) <= _LOUDNESS_TOLERANCE_LU and (
            peak is None or peak <= DELIVERY_TRUE_PEAK + 0.5
        )
        peak_txt = f"{peak:.1f} dBTP" if peak is not None else "n/a"
        return QACheckResult(
            name="loudness_streaming_target",
            passed=ok,
            detail=(
                f"{lufs:.1f} LUFS, true peak {peak_txt} "
                f"(target {DELIVERY_LUFS:.0f} LUFS, peak <= {DELIVERY_TRUE_PEAK:.0f} dBTP; advisory)"
            ),
        )
