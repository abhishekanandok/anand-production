"""Project request and response schemas."""

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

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

LiveWebMode = Literal["auto", "always", "off"]


def _extract_short_topic(raw_text: str, max_len: int = 240) -> str:
    """Derive a clean topic headline from a long multi-line creative brief."""
    for line in raw_text.splitlines():
        cleaned = re.sub(r"^[#>*`\-\s\"']+", "", line).strip().strip("\"'")
        if len(cleaned) >= 2:
            if len(cleaned) <= max_len:
                return cleaned
            return cleaned[: max_len - 3].rstrip() + "..."
    return raw_text.strip()[:max_len]


def _resolve_video_focus_defaults(focus: str, topic: str) -> dict[str, Any]:
    """Choose best production mode, style, and category when creator picks Auto or a core focus."""
    low = topic.lower()
    chosen = focus.strip().lower()
    if chosen == "auto":
        if any(
            k in low
            for k in (
                "character",
                "host",
                "avatar",
                "speak",
                "talking",
                "dialogue",
                "podcast",
                "interview",
                "coach",
            )
        ):
            chosen = "character_speaking"
        elif any(
            k in low
            for k in (
                "story",
                "tale",
                "mystery",
                "adventure",
                "myth",
                "journey",
                "crime",
                "real-life",
                "fiction",
                "legend",
            )
        ):
            chosen = "storytelling"
        else:
            chosen = "documentary"

    cat = ProjectCategory.SCIENCE.value
    if any(k in low for k in ("history", "ancient", "king", "war", "1830", "1900", "century")):
        cat = ProjectCategory.HISTORY.value
    elif any(k in low for k in ("mystery", "secret", "unsolved", "ghost", "ufo")):
        cat = ProjectCategory.MYSTERY.value
    elif any(k in low for k in ("ai", "tech", "software", "robot", "computer", "code")):
        cat = ProjectCategory.TECHNOLOGY.value
    elif any(k in low for k in ("story", "tale", "legend", "boy", "girl", "man", "woman")):
        cat = ProjectCategory.INTERESTING_STORIES.value

    if chosen == "character_speaking":
        return {
            "production_mode": ProductionMode.CINEMATIC_AI.value,
            "content_style": ContentStyle.ANIMATED_STORYTELLING.value,
            "visual_style": "3D character speaking animation + studio lighting",
            "narration_preference": NarrationPreference.MULTIPLE_SPEAKERS.value,
            "category": cat,
        }
    if chosen == "storytelling":
        return {
            "production_mode": ProductionMode.CINEMATIC_AI.value,
            "content_style": ContentStyle.CINEMATIC_STORYTELLING.value,
            "visual_style": "Continuous cinematic storytelling + recurring character continuity",
            "narration_preference": NarrationPreference.MULTIPLE_SPEAKERS.value,
            "category": cat,
        }
    return {
        "production_mode": ProductionMode.DOCUMENTARY.value,
        "content_style": ContentStyle.DOCUMENTARY.value,
        "visual_style": "3D reconstruction + motion graphics + documentary cinema",
        "narration_preference": NarrationPreference.MULTIPLE_SPEAKERS.value,
        "category": cat,
    }


class ProjectCreate(BaseModel):
    """Payload to create a new video production project."""

    topic: str = Field(..., min_length=2, max_length=500)
    title: str | None = Field(default=None, max_length=200)
    video_focus: str | None = Field(default=None, max_length=40)
    production_mode: ProductionMode = ProductionMode.DOCUMENTARY
    category: ProjectCategory = ProjectCategory.SCIENCE
    language: ProjectLanguage = ProjectLanguage.HINGLISH
    target_duration_seconds: int = Field(default=60, ge=15, le=7200)
    content_style: ContentStyle = ContentStyle.DOCUMENTARY
    visual_style: str = Field(
        default="3D animation + cinematic AI video",
        min_length=2,
        max_length=150,
    )
    narration_preference: NarrationPreference = NarrationPreference.MULTIPLE_SPEAKERS
    output_format: OutputFormat = OutputFormat.SHORTS_9_16
    humor_level: str = Field(default="Moderate", max_length=50)
    meme_usage_enabled: bool = True
    autonomous_mode: bool = False
    target_audience: str = Field(
        default="General Indian & global YouTube audience",
        max_length=200,
    )
    tone: str = Field(default="Engaging & informative", max_length=100)
    reference_urls: list[str] = Field(default_factory=list, max_length=20)
    # Faceless = narrated voice-over; nobody on screen speaks (no lip-sync to get wrong).
    faceless: bool = True
    # A cloned voice (voice_clones collection) that narrates this video; None = AI casting.
    voice_clone_id: str | None = None
    # Pause for human approval of the shot plan (None = the studio default setting).
    review_storyboard: bool | None = None
    # Live internet knowledge (fresh news, papers, stats, meme formats via Google Search):
    # auto = only when the brief is about current events.
    live_web: LiveWebMode = "auto"
    additional_instructions: str = Field(default="", max_length=30000)
    style_skill_ids: list[str] = Field(default_factory=list, max_length=3)
    template_id: str | None = Field(default=None, max_length=80)
    max_budget_usd: float | None = Field(default=None, ge=0.0, le=10000.0)
    idempotency_key: str | None = Field(default=None, max_length=128)

    @model_validator(mode="before")
    @classmethod
    def _promote_long_prompt_to_instructions(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        copied = dict(data)
        raw_topic = copied.get("topic")
        if isinstance(raw_topic, str) and len(raw_topic.strip()) > 500:
            full_prompt = raw_topic.strip()
            short_topic = _extract_short_topic(full_prompt, max_len=240)
            copied["topic"] = short_topic
            if not copied.get("title"):
                copied["title"] = short_topic[:180]
            existing_extra = str(copied.get("additional_instructions") or "").strip()
            copied["additional_instructions"] = (
                f"{full_prompt}\n\n{existing_extra}".strip() if existing_extra else full_prompt
            )

        focus = copied.get("video_focus")
        if isinstance(focus, str) and focus.strip():
            inferred = _resolve_video_focus_defaults(focus, str(copied.get("topic") or ""))
            for key, val in inferred.items():
                if key not in copied or copied.get(key) is None:
                    copied[key] = val
        return copied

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
    autonomous_mode: bool | None = None
    target_audience: str | None = Field(default=None, max_length=200)
    tone: str | None = Field(default=None, max_length=100)
    reference_urls: list[str] | None = None
    faceless: bool | None = None
    voice_clone_id: str | None = None
    review_storyboard: bool | None = None
    live_web: LiveWebMode | None = None
    additional_instructions: str | None = Field(default=None, max_length=30000)
    style_skill_ids: list[str] | None = Field(default=None, max_length=3)
    template_id: str | None = Field(default=None, max_length=80)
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
    autonomous_mode: bool = False
    target_audience: str = "General Indian & global YouTube audience"
    tone: str = "Engaging & informative"
    reference_urls: list[str] = Field(default_factory=list)
    additional_instructions: str = ""
    style_skill_ids: list[str] = Field(default_factory=list)
    template_id: str | None = None
    max_budget_usd: float | None = None
    # Poster for cards/editor: the generated thumbnail, else the first keyframe.
    cover_url: str | None = None
    faceless: bool = False
    # Distilled from the creator's reference images and websites (see project_context.py).
    context_brief: str = ""
    context_sources: list[dict[str, Any]] = Field(default_factory=list)
    review_storyboard: bool | None = None
    voice_clone_id: str | None = None
    live_web: LiveWebMode = "auto"
    # Dated news/papers/stats/meme formats found on the live web (see web_knowledge.py).
    web_knowledge: list[dict[str, Any]] = Field(default_factory=list)
    web_knowledge_date: str | None = None
    # Creator feedback from storyboard reviews; applied to research, script and shot planning.
    review_notes: list[str] = Field(default_factory=list)
    # Scenes/lines/on-screen text pulled verbatim from a creator-written brief ({} = none).
    creator_script: dict[str, Any] | None = None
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
