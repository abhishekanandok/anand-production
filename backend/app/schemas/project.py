"""Project request and response schemas."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import (
    ContentStyle,
    GenerationStatus,
    NarrationPreference,
    OutputFormat,
    ProductionMode,
    ProductionStage,
    ProjectCategory,
    ProjectLanguage,
)


class ProjectCreate(BaseModel):
    """Payload to create a new video production project."""

    topic: str = Field(..., min_length=2, max_length=500)
    title: str | None = Field(default=None, max_length=200)
    production_mode: ProductionMode = ProductionMode.DOCUMENTARY
    category: ProjectCategory = ProjectCategory.SCIENCE
    language: ProjectLanguage = ProjectLanguage.HINGLISH
    target_duration_seconds: int = Field(default=600, ge=15, le=7200)
    content_style: ContentStyle = ContentStyle.DOCUMENTARY
    visual_style: str = Field(
        default="3D animation + cinematic AI video",
        min_length=2,
        max_length=150,
    )
    narration_preference: NarrationPreference = NarrationPreference.MULTIPLE_SPEAKERS
    output_format: OutputFormat = OutputFormat.YOUTUBE_16_9
    humor_level: str = Field(default="Moderate", max_length=50)
    meme_usage_enabled: bool = True
    target_audience: str = Field(
        default="General Indian & global YouTube audience",
        max_length=200,
    )
    tone: str = Field(default="Engaging & informative", max_length=100)
    reference_urls: list[str] = Field(default_factory=list, max_length=20)
    additional_instructions: str = Field(default="", max_length=2000)
    max_budget_usd: float | None = Field(default=None, ge=0.0, le=10000.0)
    idempotency_key: str | None = Field(default=None, max_length=128)

    @field_validator("topic", "visual_style", mode="before")
    @classmethod
    def _strip_non_empty(cls, value: str) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Field cannot be empty or whitespace.")
        return value.strip()

    @field_validator("title", mode="before")
    @classmethod
    def _strip_optional_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class ProjectUpdate(BaseModel):
    """Editable project fields."""

    title: str | None = Field(default=None, min_length=2, max_length=200)
    topic: str | None = Field(default=None, min_length=2, max_length=500)
    production_mode: ProductionMode | None = None
    category: ProjectCategory | None = None
    language: ProjectLanguage | None = None
    target_duration_seconds: int | None = Field(default=None, ge=15, le=7200)
    content_style: ContentStyle | None = None
    visual_style: str | None = Field(default=None, min_length=2, max_length=150)
    narration_preference: NarrationPreference | None = None
    output_format: OutputFormat | None = None
    humor_level: str | None = Field(default=None, max_length=50)
    meme_usage_enabled: bool | None = None
    target_audience: str | None = Field(default=None, max_length=200)
    tone: str | None = Field(default=None, max_length=100)
    reference_urls: list[str] | None = None
    additional_instructions: str | None = Field(default=None, max_length=2000)
    max_budget_usd: float | None = Field(default=None, ge=0.0, le=10000.0)

    @field_validator("topic", "title", "visual_style", mode="before")
    @classmethod
    def _strip_if_present(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace.")
        return cleaned


class GenerationJobResponse(BaseModel):
    id: str
    project_id: str
    scene_id: str | None = None
    job_type: str
    status: GenerationStatus
    progress: int = Field(default=0, ge=0, le=100)
    provider: str
    model: str
    retry_count: int = 0
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AssetResponse(BaseModel):
    id: str
    project_id: str
    scene_id: str | None = None
    asset_type: str
    provider: str
    model: str
    prompt: str | None = None
    output_path: str
    status: str
    approval_status: str
    cost_usd: float = 0.0
    created_at: datetime
    updated_at: datetime


class CostRecordResponse(BaseModel):
    id: str
    project_id: str
    job_id: str | None = None
    provider: str
    model: str
    task_type: str
    input_units: int = 0
    output_units: int = 0
    estimated_cost_usd: float = 0.0
    actual_cost_usd: float | None = None
    created_at: datetime


class ProjectSummary(BaseModel):
    """Dashboard summary card data for a project."""

    id: str
    title: str
    topic: str
    production_mode: ProductionMode = ProductionMode.DOCUMENTARY
    category: ProjectCategory
    language: ProjectLanguage
    target_duration_seconds: int
    content_style: ContentStyle
    visual_style: str
    narration_preference: NarrationPreference
    output_format: OutputFormat
    humor_level: str
    meme_usage_enabled: bool
    target_audience: str = "General Indian & global YouTube audience"
    tone: str = "Engaging & informative"
    reference_urls: list[str] = Field(default_factory=list)
    additional_instructions: str = ""
    max_budget_usd: float | None = None
    current_stage: ProductionStage
    status: GenerationStatus
    estimated_cost_usd: float = 0.0
    actual_cost_usd: float = 0.0
    completed_tasks: int = 0
    pending_tasks: int = 0
    created_at: datetime
    updated_at: datetime


class ProjectDetail(ProjectSummary):
    """Full project workspace payload."""

    storage_dir: str
    jobs: list[GenerationJobResponse] = Field(default_factory=list)
    assets: list[AssetResponse] = Field(default_factory=list)
    cost_records: list[CostRecordResponse] = Field(default_factory=list)


class ProjectListResponse(BaseModel):
    items: list[ProjectSummary]
    total: int
