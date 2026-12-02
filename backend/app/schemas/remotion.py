"""Schemas for Remotion motion-graphics spec generation and rendering."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

RemotionTemplateType = Literal[
    "kinetic_text",
    "diagram",
    "chart",
    "timeline",
    "map",
    "ui_demo",
    "infographic",
]


class RemotionItemSpec(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    value: str = Field(default="", max_length=80)
    detail: str = Field(default="", max_length=240)
    numeric_value: float | None = Field(default=None, ge=0.0, le=100000.0)


class AIRemotionSpecOutput(BaseModel):
    template_type: RemotionTemplateType = "kinetic_text"
    headline: str = Field(min_length=1, max_length=120)
    subheadline: str = Field(default="", max_length=240)
    accent_color: str = Field(default="#6366f1", pattern=r"^#[0-9a-fA-F]{6}$")
    secondary_color: str = Field(default="#22d3ee", pattern=r"^#[0-9a-fA-F]{6}$")
    background_color: str = Field(default="#07090f", pattern=r"^#[0-9a-fA-F]{6}$")
    camera_motion: str = Field(default="Slow push-in", max_length=80)
    items: list[RemotionItemSpec] = Field(default_factory=list, max_length=8)
    custom_tsx_body: str | None = Field(
        default=None,
        description="Optional JSX/TSX helper component snippet isolated inside remotion/src/generated/.",
    )


class RemotionRenderRequest(BaseModel):
    preview_only: bool = Field(
        default=False,
        description="Render a fast single PNG still frame instead of full MP4 video.",
    )
    frame: int = Field(default=30, ge=0, le=3600)
    template_override: RemotionTemplateType | None = None
    force_refresh: bool = False
    fps: int = Field(default=30, ge=24, le=60)


class RemotionRenderResponse(BaseModel):
    scene_id: str
    asset: dict[str, Any]
    spec: dict[str, Any]
    generated_tsx_path: str
    repair_attempts: int = 0
    cached: bool = False
    preview_only: bool = False
