"""Style & technique skill library (built-in styles, learned lessons, versioning).

Reference-video upload/analysis was removed: styles now come from built-in templates
(`video_templates.py`) and improve through Studio Memory after every production.
"""

from __future__ import annotations

from typing import Any

from app.providers.blender.runner import BLENDER_TEMPLATE_CATALOG
from app.repositories.skill_repo import SkillRepository
from app.schemas.skill import (
    CreativeSkillResponse,
    CreativeSkillVersionResponse,
    SkillApprovalRequest,
    SkillUpdateRequest,
    SkillValidationStatus,
)
from app.services.style_context import normalize_style_fields

_KNOWN_REMOTION_TEMPLATES = frozenset(
    {"kinetic_text", "diagram", "chart", "timeline", "map", "ui_demo", "infographic"}
)
_KNOWN_CAMERA_MOVEMENTS = frozenset({"push_in", "pull_out", "pan", "tilt", "drift"})


def verify_executable_templates(
    candidate: dict[str, Any],
) -> tuple[list[str], list[str], list[str]]:
    """Keep only template bindings the renderers actually have."""
    remotion_valid = [
        t for t in candidate.get("remotion_templates") or [] if t in _KNOWN_REMOTION_TEMPLATES
    ]
    blender_valid = [
        b for b in candidate.get("blender_templates") or [] if b in BLENDER_TEMPLATE_CATALOG
    ]
    verified = list(candidate.get("verified_methods") or [])
    for t in remotion_valid:
        entry = f"Verified Remotion template '{t}' available in studio renderer"
        if entry not in verified:
            verified.append(entry)
    for b in blender_valid:
        entry = f"Verified Blender 3D template '{b}' available in studio catalog"
        if entry not in verified:
            verified.append(entry)
    cam = str(candidate.get("camera_language") or "").lower()
    for preset in sorted(_KNOWN_CAMERA_MOVEMENTS):
        if preset in cam:
            entry = f"Verified FFmpeg camera motion preset '{preset}'"
            if entry not in verified:
                verified.append(entry)
    return remotion_valid, blender_valid, verified


class SkillService:
    def __init__(self, *, skill_repo: SkillRepository) -> None:
        self._skill_repo = skill_repo

    async def list_skills(
        self, *, status: str | None = None, q: str | None = None
    ) -> list[CreativeSkillResponse]:
        docs = await self._skill_repo.list_skills(status=status, query=q)
        return [CreativeSkillResponse(**d) for d in docs]

    async def get_skill(self, skill_id: str) -> CreativeSkillResponse:
        return CreativeSkillResponse(**(await self._skill_repo.get_skill(skill_id)))

    async def list_skill_versions(self, skill_id: str) -> list[CreativeSkillVersionResponse]:
        docs = await self._skill_repo.list_versions(skill_id)
        return [CreativeSkillVersionResponse(**d) for d in docs]

    async def approve_skill(
        self, skill_id: str, payload: SkillApprovalRequest
    ) -> CreativeSkillResponse:
        cur = await self._skill_repo.get_skill(skill_id)
        notes = list(cur.get("feedback_notes") or [])
        if payload.notes and payload.notes.strip():
            notes.append(payload.notes.strip())
        updated = await self._skill_repo.update_skill(
            skill_id,
            {"validation_status": payload.status.value, "feedback_notes": notes},
            bump_version=False,
            change_note=f"Validation status changed to {payload.status.value}",
        )
        return CreativeSkillResponse(**updated)

    async def update_skill(
        self, skill_id: str, payload: SkillUpdateRequest
    ) -> CreativeSkillResponse:
        cur = await self._skill_repo.get_skill(skill_id)
        raw_updates = payload.model_dump(exclude_unset=True)
        edit_note = str(raw_updates.pop("edit_notes", None) or "Creator edited skill definition")
        raw_updates = normalize_style_fields(raw_updates)
        rem_valid, bl_valid, verified = verify_executable_templates({**cur, **raw_updates})
        raw_updates["remotion_templates"] = rem_valid
        raw_updates["blender_templates"] = bl_valid
        raw_updates["verified_methods"] = verified
        was_approved = cur.get("validation_status") == SkillValidationStatus.APPROVED.value
        updated = await self._skill_repo.update_skill(
            skill_id,
            raw_updates,
            bump_version=was_approved or bool(raw_updates),
            change_note=edit_note,
        )
        return CreativeSkillResponse(**updated)
