"""Schemas for autonomous YouTube-trending Autopilot pipeline execution."""

from __future__ import annotations

from pydantic import BaseModel, Field


class AIYouTubeTrendPlan(BaseModel):
    viral_hook_angle: str = Field(min_length=5, max_length=400)
    pacing_tempo: str = Field(default="Fast dynamic cuts with 3-5s visual shifts", max_length=200)
    visual_direction: str = Field(
        default="Hybrid Remotion motion graphics + cinematic AI visuals with smooth Ken Burns camera motion",
        max_length=300,
    )
    music_vibe: str = Field(
        default="Modern synth-orchestral underscore with ducked dialogue", max_length=200
    )
    scene_mix_guidance: str = Field(default="", max_length=500)


class AutopilotRequest(BaseModel):
    youtube_trend_strategy: bool = True
    preview_only: bool = False
    override_budget: bool = False
    run_synchronously: bool = False


class AutopilotStatusResponse(BaseModel):
    project_id: str
    status: str
    current_step: str
    completed_steps: list[str] = Field(default_factory=list)
    trend_plan: AIYouTubeTrendPlan | None = None
    export_id: str | None = None
    export_url: str | None = None
    error_message: str | None = None
    warnings: list[str] = Field(default_factory=list)
