"""Schemas for Phase 1 Pipeline State, Resumability, Feedback, and Artifacts."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import ProductionMode

MODE_STAGE_ORDER: dict[str, tuple[str, ...]] = {
    ProductionMode.DOCUMENTARY.value: (
        "research",
        "script",
        "voice",
        "alignment",
        "storyboard",
        "approval",
        "visuals",
        "composition",
        "render",
        "export",
    ),
    ProductionMode.MOTION_GRAPHICS.value: (
        "script",
        "voice",
        "alignment",
        "storyboard",
        "approval",
        "remotion_codegen",
        "render",
        "export",
    ),
    ProductionMode.CINEMATIC_AI.value: (
        "research",
        "script",
        "characters",
        "voice",
        "alignment",
        "storyboard",
        "approval",
        "visuals",
        "composition",
        "render",
        "export",
    ),
    ProductionMode.AUDIO_TO_VIDEO.value: (
        "audio_upload",
        "alignment",
        "storyboard",
        "approval",
        "visuals",
        "composition",
        "render",
        "export",
    ),
}


def stages_for_mode(production_mode: str | None) -> tuple[str, ...]:
    """Return ordered pipeline stage names for a production mode."""
    return MODE_STAGE_ORDER.get(
        (production_mode or ProductionMode.DOCUMENTARY.value).lower(),
        MODE_STAGE_ORDER[ProductionMode.DOCUMENTARY.value],
    )


class StageExecutionRecord(BaseModel):
    stage: str
    status: str
    started_at: str | None = None
    completed_at: str | None = None
    retry_count: int = 0
    error_message: str | None = None
    artifact_path: str | None = None


class ArtifactInfoResponse(BaseModel):
    name: str
    size_bytes: int
    updated_at: float
    exists: bool = True


class ArtifactListResponse(BaseModel):
    project_id: str
    items: list[ArtifactInfoResponse]
    total: int


class ArtifactContentResponse(BaseModel):
    project_id: str
    name: str
    content_type: str
    content: str


class PipelineStatusResponse(BaseModel):
    project_id: str
    production_mode: str
    overall_status: str
    current_stage: str
    last_completed_stage: str | None = None
    failed_stage: str | None = None
    retry_count: int = 0
    can_resume: bool = False
    stages_order: list[str] = Field(default_factory=list)
    stages: dict[str, StageExecutionRecord] = Field(default_factory=dict)
    artifacts: list[ArtifactInfoResponse] = Field(default_factory=list)
    max_budget_usd: float | None = None
    spent_usd: float = 0.0
    updated_at: str | None = None


class PipelineStageTransitionRequest(BaseModel):
    stage: str = Field(..., min_length=2, max_length=50)
    status: str = Field(..., pattern="^(pending|running|completed|failed|cancelled)$")
    error_message: str | None = Field(default=None, max_length=1000)
    artifact_name: str | None = Field(default=None, max_length=120)


class PipelineResumeRequest(BaseModel):
    from_stage: str | None = Field(default=None, max_length=50)
    reset_retry_counter: bool = False


class FeedbackCreateRequest(BaseModel):
    target_type: str = Field(default="project", max_length=40)
    target_id: str | None = Field(default=None, max_length=100)
    author: str = Field(default="creator", max_length=60)
    comment: str = Field(..., min_length=2, max_length=2000)
    action: str = Field(default="note", max_length=40)
    metadata: dict[str, Any] = Field(default_factory=dict)
