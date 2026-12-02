"""Schemas for Phase 6 Blender 3D animation and character references."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


class TemplateInfoResponse(BaseModel):
    template_id: str
    name: str
    category: str
    description: str
    supported_aspect_ratios: list[str]
    default_parameters: dict[str, Any]


class TemplateCatalogResponse(BaseModel):
    blender_installed: bool
    blender_executable: str | None = None
    templates: list[TemplateInfoResponse]


class Render3DSceneRequest(BaseModel):
    template_id: str | None = None
    camera_distance: float | None = Field(default=None, gt=0.5, le=200.0)
    camera_movement: str | None = Field(default=None, max_length=80)
    lighting_intensity: float | None = Field(default=None, gt=0.0, le=5000.0)
    duration_seconds: int | None = Field(default=None, ge=1, le=120)
    aspect_ratio: str | None = Field(default=None)
    extra_parameters: dict[str, Any] = Field(default_factory=dict)
    force_regenerate: bool = False
    is_reusable: bool = True

    @field_validator("aspect_ratio")
    @classmethod
    def _validate_ar(cls, value: str | None) -> str | None:
        if value is not None and value not in {"16:9", "9:16", "1:1"}:
            raise ValueError(f"Unsupported aspect ratio '{value}'. Use 16:9, 9:16, or 1:1.")
        return value


class CharacterReferenceRequest(BaseModel):
    style_notes: str | None = Field(default=None, max_length=500)
    aspect_ratio: str = Field(default="1:1")
    force_regenerate: bool = False

    @field_validator("aspect_ratio")
    @classmethod
    def _validate_ar(cls, value: str) -> str:
        if value not in {"16:9", "9:16", "1:1"}:
            raise ValueError("Aspect ratio must be 16:9, 9:16, or 1:1.")
        return value
