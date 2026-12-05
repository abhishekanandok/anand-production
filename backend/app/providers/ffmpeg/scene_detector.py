"""FFmpeg/ffprobe reference video inspection, scene boundary detection, and intelligent sampling."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

from app.config import Settings
from app.core.exceptions import ProviderExecutionError
from app.providers.ffmpeg.renderer import SubprocessFFmpegEngine

_SHOWINFO_PTS_RE = re.compile(r"pts_time:([0-9]+(?:\.[0-9]+)?)")
_SCDET_SCORE_RE = re.compile(r"lavfi\.scd\.score=([0-9]+(?:\.[0-9]+)?)")


class ReferenceTechnicalMetadata(BaseModel):
    """ffprobe summary of a video file (used by post-render quality checks)."""

    duration_seconds: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    video_codec: str = ""
    audio_codec: str = ""
    has_audio: bool = False
    bitrate_kbps: int = 0
    file_size_bytes: int = 0


@dataclass
class DetectedSceneSpan:
    scene_index: int
    start_seconds: float
    end_seconds: float
    duration_seconds: float
    motion_score: float = 0.0
    needs_temporal_analysis: bool = False


@dataclass
class SampledSceneMedia:
    scene_index: int
    keyframe_path: Path | None = None
    sampled_frame_paths: list[Path] = field(default_factory=list)
    clip_path: Path | None = None


class ReferenceMediaEngine(Protocol):
    """Protocol for testing or executing reference video metadata, scene split, and sampling."""

    def check_installed(self) -> tuple[str, str]: ...

    async def extract_metadata(self, video_path: Path) -> ReferenceTechnicalMetadata: ...

    async def extract_audio_track(self, video_path: Path, output_wav: Path) -> Path | None: ...

    async def detect_scenes(
        self, video_path: Path, duration_seconds: float, threshold: float = 0.28
    ) -> list[DetectedSceneSpan]: ...

    async def sample_scene_media(
        self,
        *,
        video_path: Path,
        scenes: list[DetectedSceneSpan],
        frames_dir: Path,
        clips_dir: Path,
        max_extra_frames_per_scene: int = 3,
    ) -> list[SampledSceneMedia]: ...


def _parse_fps(raw_rate: str | None) -> float:
    if not raw_rate:
        return 0.0
    if "/" in raw_rate:
        num, den = raw_rate.split("/", 1)
        try:
            d = float(den)
            return round(float(num) / d, 3) if d > 0 else 0.0
        except ValueError:
            return 0.0
    try:
        return round(float(raw_rate), 3)
    except ValueError:
        return 0.0


class SubprocessReferenceMediaEngine:
    """Reuses SubprocessFFmpegEngine to inspect reference videos cleanly without frame flooding."""

    def __init__(
        self, settings: Settings, ffmpeg_engine: SubprocessFFmpegEngine | None = None
    ) -> None:
        self._ffmpeg = ffmpeg_engine or SubprocessFFmpegEngine(settings)

    def check_installed(self) -> tuple[str, str]:
        return self._ffmpeg.check_installed()

    async def extract_metadata(self, video_path: Path) -> ReferenceTechnicalMetadata:
        _, ffprobe_exe = self.check_installed()
        rc, out, err = await self._ffmpeg._run_cmd(
            [
                ffprobe_exe,
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(video_path),
            ]
        )
        if rc != 0 or not out:
            raise ProviderExecutionError(
                f"ffprobe failed on reference video: {err.decode('utf-8', errors='ignore')[-250:]}",
                code="REFERENCE_METADATA_FAILED",
                status_code=422,
            )
        info = json.loads(out.decode("utf-8"))
        fmt = info.get("format") or {}
        streams = info.get("streams") or []
        v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        if not v_stream:
            raise ProviderExecutionError(
                "Uploaded media does not contain a readable video stream.",
                code="NO_VIDEO_STREAM",
                status_code=422,
            )

        duration = round(float(fmt.get("duration") or v_stream.get("duration") or 0.0), 3)
        bitrate_bps = int(fmt.get("bit_rate") or v_stream.get("bit_rate") or 0)
        return ReferenceTechnicalMetadata(
            duration_seconds=max(0.0, duration),
            width=int(v_stream.get("width") or 0),
            height=int(v_stream.get("height") or 0),
            fps=_parse_fps(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate")),
            video_codec=str(v_stream.get("codec_name") or ""),
            audio_codec=str(a_stream.get("codec_name") or "") if a_stream else "",
            has_audio=a_stream is not None,
            bitrate_kbps=bitrate_bps // 1000 if bitrate_bps else 0,
            file_size_bytes=video_path.stat().st_size if video_path.exists() else 0,
        )

    async def extract_audio_track(self, video_path: Path, output_wav: Path) -> Path | None:
        ffmpeg_exe, _ = self.check_installed()
        output_wav.parent.mkdir(parents=True, exist_ok=True)
        rc, _, _ = await self._ffmpeg._run_cmd(
            [
                ffmpeg_exe,
                "-y",
                "-i",
                str(video_path),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(output_wav),
            ]
        )
        if rc == 0 and output_wav.exists() and output_wav.stat().st_size > 44:
            return output_wav
        output_wav.unlink(missing_ok=True)
        return None

    async def detect_scenes(
        self, video_path: Path, duration_seconds: float, threshold: float = 0.28
    ) -> list[DetectedSceneSpan]:
        ffmpeg_exe, _ = self.check_installed()
        total = max(0.5, float(duration_seconds or 1.0))

        # Detect visual cut boundaries with FFmpeg scene filter + showinfo timestamps
        rc, _out, err = await self._ffmpeg._run_cmd(
            [
                ffmpeg_exe,
                "-i",
                str(video_path),
                "-vf",
                f"select='gt(scene,{threshold:.2f})',showinfo",
                "-f",
                "null",
                "-",
            ]
        )
        cut_times: list[float] = []
        if rc == 0 and err:
            stderr_text = err.decode("utf-8", errors="ignore")
            for match in _SHOWINFO_PTS_RE.finditer(stderr_text):
                t = round(float(match.group(1)), 3)
                if 0.6 <= t <= (total - 0.6):
                    if not cut_times or (t - cut_times[-1]) >= 0.8:
                        cut_times.append(t)

        # Fallback: chunk long single-take videos into clean beat windows (~8s each, max 16 scenes)
        if not cut_times and total > 10.0:
            step = max(6.0, total / 12.0)
            t = step
            while t < (total - 1.5) and len(cut_times) < 15:
                cut_times.append(round(t, 3))
                t += step

        boundaries = [0.0, *cut_times, round(total, 3)]
        spans: list[DetectedSceneSpan] = []
        for idx in range(len(boundaries) - 1):
            start = boundaries[idx]
            end = boundaries[idx + 1]
            dur = round(max(0.2, end - start), 3)
            # Flag longer or denser scenes for motion frame sampling & short temporal clips
            motion_score = round(min(1.0, (0.65 if cut_times else 0.35) + min(0.35, dur / 25.0)), 3)
            needs_temporal = dur >= 2.2 and idx < 8
            spans.append(
                DetectedSceneSpan(
                    scene_index=idx + 1,
                    start_seconds=start,
                    end_seconds=end,
                    duration_seconds=dur,
                    motion_score=motion_score,
                    needs_temporal_analysis=needs_temporal,
                )
            )
        return spans

    async def _extract_frame(
        self, video_path: Path, timestamp_sec: float, out_path: Path
    ) -> Path | None:
        ffmpeg_exe, _ = self.check_installed()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        rc, _, _ = await self._ffmpeg._run_cmd(
            [
                ffmpeg_exe,
                "-y",
                "-ss",
                f"{max(0.0, timestamp_sec):.3f}",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-q:v",
                "3",
                "-vf",
                "scale='min(1280,iw)':-2",
                str(out_path),
            ]
        )
        if rc == 0 and out_path.exists() and out_path.stat().st_size > 0:
            return out_path
        out_path.unlink(missing_ok=True)
        return None

    async def _extract_clip(
        self, video_path: Path, start_sec: float, duration_sec: float, out_path: Path
    ) -> Path | None:
        ffmpeg_exe, _ = self.check_installed()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        clip_dur = min(14.0, max(0.8, duration_sec))
        rc, _, _ = await self._ffmpeg._run_cmd(
            [
                ffmpeg_exe,
                "-y",
                "-ss",
                f"{max(0.0, start_sec):.3f}",
                "-t",
                f"{clip_dur:.3f}",
                "-i",
                str(video_path),
                "-vf",
                "scale='min(960,iw)':-2",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "26",
                "-pix_fmt",
                "yuv420p",
                "-an",
                str(out_path),
            ]
        )
        if rc == 0 and out_path.exists() and out_path.stat().st_size > 0:
            return out_path
        out_path.unlink(missing_ok=True)
        return None

    async def sample_scene_media(
        self,
        *,
        video_path: Path,
        scenes: list[DetectedSceneSpan],
        frames_dir: Path,
        clips_dir: Path,
        max_extra_frames_per_scene: int = 3,
    ) -> list[SampledSceneMedia]:
        results: list[SampledSceneMedia] = []
        temporal_clips_extracted = 0

        for sc in scenes:
            mid = sc.start_seconds + (sc.duration_seconds * 0.5)
            key_path = await self._extract_frame(
                video_path, mid, frames_dir / f"scene_{sc.scene_index:03d}_key.jpg"
            )
            extra_paths: list[Path] = []
            if max_extra_frames_per_scene > 0 and sc.duration_seconds >= 2.0:
                count = min(max_extra_frames_per_scene, 2 if sc.duration_seconds < 6.0 else 3)
                for j in range(count):
                    frac = (j + 1) / (count + 1)
                    ts = sc.start_seconds + (sc.duration_seconds * frac)
                    if abs(ts - mid) < 0.35:
                        continue
                    fp = await self._extract_frame(
                        video_path, ts, frames_dir / f"scene_{sc.scene_index:03d}_f{j + 1}.jpg"
                    )
                    if fp is not None:
                        extra_paths.append(fp)

            clip_path: Path | None = None
            if sc.needs_temporal_analysis and temporal_clips_extracted < 5:
                clip_path = await self._extract_clip(
                    video_path,
                    sc.start_seconds,
                    sc.duration_seconds,
                    clips_dir / f"scene_{sc.scene_index:03d}.mp4",
                )
                if clip_path is not None:
                    temporal_clips_extracted += 1

            results.append(
                SampledSceneMedia(
                    scene_index=sc.scene_index,
                    keyframe_path=key_path,
                    sampled_frame_paths=extra_paths,
                    clip_path=clip_path,
                )
            )
        return results
