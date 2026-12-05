"""Schemas for autonomous YouTube-trending Autopilot pipeline execution."""

from __future__ import annotations

from typing import Any, Literal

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
    director_plan_id: str | None = None
    run_quality_evaluation: bool = True


class StoryboardReviewRequest(BaseModel):
    """Human decision on the shot plan autopilot paused at."""

    action: Literal["approve", "revise"]
    # "shots": re-plan the shots only. "facts": redo research + script + voice lines too
    # (use it when information or wording is wrong; the voices are recorded from the script).
    scope: Literal["shots", "facts"] = "shots"
    feedback: str = Field(default="", max_length=2000)
    run_synchronously: bool = False


class AutopilotStatusResponse(BaseModel):
    project_id: str
    status: str
    current_step: str
    stage_label: str = "Ready"
    detail: str = ""
    progress_pct: int = Field(default=0, ge=0, le=100)
    step_index: int = Field(default=0, ge=0)
    total_steps: int = Field(default=8, ge=1)
    completed_steps: list[str] = Field(default_factory=list)
    trend_plan: AIYouTubeTrendPlan | None = None
    director_plan_id: str | None = None
    quality_evaluation_id: str | None = None
    quality_score: float | None = None
    export_id: str | None = None
    export_url: str | None = None
    error_message: str | None = None
    warnings: list[str] = Field(default_factory=list)
    recent_logs: list[str] = Field(default_factory=list)
    # Live editor data: every shot's production state, the cast and the score.
    scenes: list[dict[str, Any]] = Field(default_factory=list)
    characters: list[dict[str, Any]] = Field(default_factory=list)
    music_url: str | None = None
    # Live production telemetry for the editor.
    events: list[dict[str, Any]] = Field(default_factory=list)
    started_at: str | None = None
    updated_at: str | None = None
