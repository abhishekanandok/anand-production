"""Schemas for Phase 8 FFmpeg Video Rendering, Subtitles, and Automated QA."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class RenderQualityPreset(StrEnum):
    DRAFT = "draft"
    STANDARD = "standard"
    HIGH = "high"


class SubtitleFormat(StrEnum):
    ASS = "ass"
    SRT = "srt"


class SubtitleConfig(BaseModel):
    # Off by default: captions are delivered as .srt/.ass sidecars, never burned in.
    enabled: bool = False
    format: SubtitleFormat = SubtitleFormat.ASS
    position: str = Field(default="bottom", pattern="^(bottom|top|center)$")
    font_name: str = Field(default="Arial", max_length=80)
    font_size: int = Field(default=42, ge=18, le=96)
    show_speaker_labels: bool = True
    use_speaker_colors: bool = True
    word_highlighting: bool = True
    # "karaoke": short word chunks, the word being spoken turns highlight_color and pops.
    # "classic": one line per dialogue (the old sidecar style).
    style: str = Field(default="karaoke", pattern="^(karaoke|classic)$")
    highlight_color: str = Field(default="#FFE600", pattern="^#[0-9A-Fa-f]{6}$")
    max_words: int = Field(default=3, ge=1, le=8)
    uppercase: bool = False
    # Burn each shot's exact on-screen text (titles, product names, phone numbers) ourselves.
    on_screen_text: bool = True


class RenderRequest(BaseModel):
    resolution: str | None = Field(
        default=None, pattern="^(1920x1080|1080x1920|1080x1080|1280x720)$"
    )
    fps: int = Field(default=30, ge=24, le=60)
    quality: RenderQualityPreset = RenderQualityPreset.STANDARD
    preview_only: bool = False
    enable_transitions: bool = True
    background_music_asset_id: str | None = None
    normalize_audio: bool = True
    duck_background_music: bool = True
    trim_silence: bool = False
    fade_audio_seconds: float = Field(default=0.8, ge=0.0, le=5.0)
    subtitle_config: SubtitleConfig = Field(default_factory=SubtitleConfig)
    # Synthesized attention SFX (hook hit, transition whooshes, shot-plan cues, outro ding).
    sound_effects: bool = True
    run_synchronously: bool = False


class QACheckResult(BaseModel):
    name: str
    passed: bool
    detail: str


class ExportResponse(BaseModel):
    id: str
    project_id: str
    render_job_id: str
    export_type: str
    file_path: str
    file_url: str
    subtitle_srt_path: str | None = None
    subtitle_ass_path: str | None = None
    subtitle_srt_url: str | None = None
    subtitle_ass_url: str | None = None
    resolution: str
    aspect_ratio: str
    duration_seconds: float
    file_size_bytes: int
    is_preview: bool = False
    qa_passed: bool
    qa_checks: list[QACheckResult] = Field(default_factory=list)
    created_at: datetime


class RenderJobResponse(BaseModel):
    id: str
    project_id: str
    job_type: str
    status: str
    progress: int = Field(ge=0, le=100)
    current_stage: str
    resolution: str
    aspect_ratio: str
    fps: int
    quality: RenderQualityPreset
    intermediate_scene_paths: list[str] = Field(default_factory=list)
    logs: list[str] = Field(default_factory=list)
    error_message: str | None = None
    export_id: str | None = None
    export: ExportResponse | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ProjectRendersResponse(BaseModel):
    jobs: list[RenderJobResponse]
    exports: list[ExportResponse]
