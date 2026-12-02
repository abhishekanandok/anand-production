"""Phase 4 Storyboard and Scene Planning service."""

from __future__ import annotations

import logging
from typing import Any

from app.core.exceptions import (
    BudgetExceededError,
    NotFoundError,
    StudioError,
    WorkflowPreconditionError,
)
from app.providers.executor import ProviderExecutor
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.common import ProductionStage, TaskType, utc_now
from app.schemas.storyboard import (
    AISceneItem,
    AIStoryboardOutput,
    SceneCreateRequest,
    SceneLockRequest,
    SceneRegenerateRequest,
    SceneReorderRequest,
    SceneResponse,
    SceneUpdateRequest,
    SceneValidationWarning,
    SceneVisualType,
    StoryboardGenerateRequest,
    StoryboardResponse,
    aspect_ratio_for_output_format,
)
from app.services.project_service import CostService

logger = logging.getLogger(__name__)

PROMPT_REQUIRED_VISUAL_TYPES = {
    SceneVisualType.AI_IMAGE.value,
    SceneVisualType.AI_VIDEO.value,
    SceneVisualType.BLENDER_3D.value,
    SceneVisualType.CHARACTER_ANIMATION.value,
}


def compute_storyboard_warnings(
    scenes: list[dict[str, Any]], valid_dialogue_ids: set[str]
) -> list[SceneValidationWarning]:
    """Detect missing visual prompts and broken dialogue references."""
    warnings: list[SceneValidationWarning] = []
    for scene in scenes:
        sid = scene["id"]
        vtype = scene.get("visual_type")
        prompt = (scene.get("visual_prompt") or "").strip()
        if vtype in PROMPT_REQUIRED_VISUAL_TYPES and not prompt:
            warnings.append(
                SceneValidationWarning(
                    scene_id=sid,
                    code="MISSING_VISUAL_PROMPT",
                    message=(
                        f"Scene '{scene.get('title')}' uses '{vtype}' but has no visual prompt."
                    ),
                )
            )
        for did in scene.get("dialogue_ids") or []:
            if did not in valid_dialogue_ids:
                warnings.append(
                    SceneValidationWarning(
                        scene_id=sid,
                        code="MISSING_DIALOGUE_REFERENCE",
                        message=(
                            f"Scene '{scene.get('title')}' references missing dialogue '{did}'."
                        ),
                    )
                )
    return warnings


class StoryboardService:
    """Manages AI storyboard generation, scene locking, reordering, and validation."""

    def __init__(
        self,
        *,
        project_repo: ProjectRepository,
        rs_repo: ResearchScriptRepository,
        cd_repo: CharacterDialogueRepository,
        sb_repo: StoryboardRepository,
        cost_service: CostService,
        executor: ProviderExecutor,
    ) -> None:
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._cd_repo = cd_repo
        self._sb_repo = sb_repo
        self._cost_service = cost_service
        self._executor = executor

    async def _build_response(
        self, sb: dict[str, Any], scenes: list[dict[str, Any]]
    ) -> StoryboardResponse:
        dialogues = await self._cd_repo.list_dialogues(sb["project_id"])
        valid_ids = {d["id"] for d in dialogues}
        warnings = compute_storyboard_warnings(scenes, valid_ids)
        return StoryboardResponse(
            **sb,
            scenes=[SceneResponse(**s) for s in scenes],
            validation_warnings=warnings,
        )

    async def generate_storyboard(
        self, project_id: str, payload: StoryboardGenerateRequest
    ) -> StoryboardResponse:
        project = await self._project_repo.get_project(project_id)
        script = await self._rs_repo.get_latest_script(project_id)
        if script is None:
            raise WorkflowPreconditionError(
                "Generate a script before building a storyboard.",
                code="SCRIPT_MISSING",
                recovery_hint="Create and review a script in Phase 2 first.",
            )

        summary = await self._cost_service.get_global_summary()
        if (
            summary.cost_tracking_enabled
            and summary.budget_exceeded
            and summary.require_approval_before_expensive_generation
            and not payload.override_budget
        ):
            raise BudgetExceededError(summary.current_month_actual_usd, summary.monthly_budget_usd)

        characters = await self._cd_repo.list_project_characters(project_id)
        dialogues = await self._cd_repo.list_dialogues(project_id)
        logger.info(
            "[Storyboard] Planning scenes for project=%s (%s)...",
            project_id,
            project["output_format"],
        )

        char_ref_by_key = {
            c["speaker_key"]: (
                f"{c['name']} ({c['role']}): {c.get('consistency_instructions') or c.get('visual_reference') or ''}"
            ).strip()
            for c in characters
        }
        dialogues_by_section: dict[str, list[str]] = {}
        for d in dialogues:
            dialogues_by_section.setdefault(d["section_id"], []).append(d["id"])

        aspect = aspect_ratio_for_output_format(project["output_format"])
        sections_text = "\n\n".join(
            f"[section_id={s['section_id']}] {s['title']} (~{s['estimated_duration_seconds']}s)\n{s['narration_text']}"
            for s in script["sections"]
        )
        chars_text = "\n".join(f"- {k}: {v}" for k, v in char_ref_by_key.items()) or "Narrator only"
        extra = (
            f"\nExtra instructions: {payload.additional_instructions}"
            if payload.additional_instructions
            else ""
        )

        system_prompt = (
            "You are a cinematic video director & storyboard planner. Divide the script into "
            "dynamic, visually engaging scenes using a smart mix of 'blender_3d', 'ai_video', "
            "'ai_image', 'character_animation', 'motion_graphics_2d', 'text_animation', and "
            "'meme_reaction' (only if humor enabled). Do NOT use expensive ai_video for every scene."
        )
        user_prompt = (
            f"Topic: {project['topic']}\n"
            f"Visual Style: {project['visual_style']}\n"
            f"Aspect Ratio: {aspect}\n"
            f"Humor: {project['humor_level']} (Memes enabled: {project['meme_usage_enabled']})\n"
            f"Characters:\n{chars_text}\n\n"
            f"Script Sections:\n{sections_text}"
            f"{extra}"
        )

        result = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=AIStoryboardOutput,
        )
        parsed = result.parsed_json or {}
        raw_scenes = parsed.get("scenes") or []

        scenes_payload: list[dict[str, Any]] = []
        for item in raw_scenes:
            sec_id = item.get("section_id") or script["sections"][0]["section_id"]
            d_ids = item.get("dialogue_ids") or dialogues_by_section.get(sec_id, [])
            chars = item.get("characters") or []
            auto_ref = "; ".join(
                char_ref_by_key[k] for k in chars if k in char_ref_by_key and char_ref_by_key[k]
            )
            scenes_payload.append(
                {
                    **item,
                    "dialogue_ids": d_ids,
                    "character_reference": item.get("character_reference") or auto_ref,
                    "aspect_ratio": aspect,
                }
            )

        sb_fields = {
            "script_id": script["id"],
            "status": "draft",
            "approved_at": None,
            "provider": result.provider,
            "model": result.model,
            "fallback_used": result.fallback_used,
            "original_provider": result.original_provider,
            "original_model": result.original_model,
            "original_error": result.original_error,
            "estimated_cost_usd": result.estimated_cost_usd,
        }
        sb_doc, saved_scenes = await self._sb_repo.save_storyboard_and_scenes(
            project_id=project_id,
            storyboard_fields=sb_fields,
            scenes_payload=scenes_payload,
            preserve_locked=payload.preserve_locked_scenes,
        )
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=result.provider,
            model=result.model,
            task_type=TaskType.STRUCTURE.value,
            input_units=result.input_units,
            output_units=result.output_units,
            estimated_cost_usd=result.estimated_cost_usd,
            new_stage=ProductionStage.STORYBOARD.value,
        )
        return await self._build_response(sb_doc, saved_scenes)

    async def get_storyboard(self, project_id: str) -> StoryboardResponse:
        await self._project_repo.get_project(project_id)
        pair = await self._sb_repo.get_latest_storyboard(project_id)
        if pair is None:
            raise NotFoundError("Storyboard", project_id)
        sb_doc, scenes = pair
        return await self._build_response(sb_doc, scenes)

    async def approve_storyboard(self, project_id: str) -> StoryboardResponse:
        await self._project_repo.get_project(project_id)
        pair = await self._sb_repo.get_latest_storyboard(project_id)
        if pair is None:
            raise WorkflowPreconditionError(
                "No storyboard exists yet to approve.",
                recovery_hint="Generate a storyboard first before approving.",
            )
        sb_doc, scenes = pair
        updated_sb = await self._sb_repo.update_storyboard(
            sb_doc["id"], {"status": "approved", "approved_at": utc_now()}
        )
        await self._rs_repo.update_project_stage(project_id, ProductionStage.ASSETS.value)
        return await self._build_response(updated_sb, scenes)

    async def add_scene(self, project_id: str, payload: SceneCreateRequest) -> SceneResponse:
        project = await self._project_repo.get_project(project_id)
        pair = await self._sb_repo.get_latest_storyboard(project_id)
        if pair is None:
            # Create a lightweight storyboard container if user builds scenes manually
            sb_doc, _ = await self._sb_repo.save_storyboard_and_scenes(
                project_id=project_id,
                storyboard_fields={
                    "script_id": "manual",
                    "status": "draft",
                    "approved_at": None,
                    "provider": "manual",
                    "model": "manual",
                    "fallback_used": False,
                    "original_provider": None,
                    "original_model": None,
                    "original_error": None,
                    "estimated_cost_usd": 0.0,
                },
                scenes_payload=[],
                preserve_locked=False,
            )
            sb_id = sb_doc["id"]
            existing_scenes: list[dict[str, Any]] = []
        else:
            sb_id = pair[0]["id"]
            existing_scenes = pair[1]

        next_idx = max((s["order_index"] for s in existing_scenes), default=-1) + 1
        fields = payload.model_dump(mode="json")
        fields["aspect_ratio"] = payload.aspect_ratio or aspect_ratio_for_output_format(
            project["output_format"]
        )
        fields["order_index"] = next_idx
        fields["is_locked"] = False
        created = await self._sb_repo.create_scene(
            project_id=project_id, storyboard_id=sb_id, fields=fields
        )
        return SceneResponse(**created)

    async def update_scene(self, scene_id: str, payload: SceneUpdateRequest) -> SceneResponse:
        current = await self._sb_repo.get_scene(scene_id)
        if current.get("is_locked"):
            raise StudioError(
                f"Scene '{current['title']}' is locked and cannot be edited until unlocked.",
                code="SCENE_LOCKED",
                status_code=409,
                recovery_hint="Unlock the scene first before modifying it.",
            )
        updates = payload.model_dump(exclude_unset=True, mode="json")
        if not updates:
            return SceneResponse(**current)
        updated = await self._sb_repo.update_scene(scene_id, updates)
        return SceneResponse(**updated)

    async def set_scene_lock(self, scene_id: str, payload: SceneLockRequest) -> SceneResponse:
        await self._sb_repo.get_scene(scene_id)
        updated = await self._sb_repo.update_scene(scene_id, {"is_locked": payload.locked})
        return SceneResponse(**updated)

    async def delete_scene(self, scene_id: str) -> None:
        current = await self._sb_repo.get_scene(scene_id)
        if current.get("is_locked"):
            raise StudioError(
                f"Scene '{current['title']}' is locked and cannot be deleted.",
                code="SCENE_LOCKED",
                status_code=409,
                recovery_hint="Unlock the scene first before deleting it.",
            )
        await self._sb_repo.delete_scene(scene_id)

    async def reorder_scenes(
        self, project_id: str, payload: SceneReorderRequest
    ) -> StoryboardResponse:
        await self._project_repo.get_project(project_id)
        pair = await self._sb_repo.get_latest_storyboard(project_id)
        if pair is None:
            raise NotFoundError("Storyboard", project_id)
        sb_doc, scenes = pair
        existing_ids = {s["id"] for s in scenes}
        if set(payload.scene_ids) != existing_ids or len(payload.scene_ids) != len(scenes):
            raise StudioError(
                "Reorder list must contain every scene ID in the storyboard exactly once.",
                code="INVALID_SCENE_ORDER",
                status_code=422,
            )
        for idx, sid in enumerate(payload.scene_ids):
            await self._sb_repo.update_scene(sid, {"order_index": idx})
        updated_scenes = await self._sb_repo.list_scenes(project_id)
        return await self._build_response(sb_doc, updated_scenes)

    async def regenerate_scene(
        self, scene_id: str, payload: SceneRegenerateRequest
    ) -> SceneResponse:
        current = await self._sb_repo.get_scene(scene_id)
        if current.get("is_locked"):
            raise StudioError(
                f"Scene '{current['title']}' is locked and cannot be regenerated.",
                code="SCENE_LOCKED",
                status_code=409,
                recovery_hint="Unlock the scene first before regenerating it.",
            )

        summary = await self._cost_service.get_global_summary()
        if (
            summary.cost_tracking_enabled
            and summary.budget_exceeded
            and summary.require_approval_before_expensive_generation
            and not payload.override_budget
        ):
            raise BudgetExceededError(summary.current_month_actual_usd, summary.monthly_budget_usd)

        project = await self._project_repo.get_project(current["project_id"])
        system_prompt = (
            "You are regenerating ONE scene in an existing video storyboard without changing "
            "any other scenes."
        )
        user_prompt = (
            f"Topic: {project['topic']}\n"
            f"Visual Style: {project['visual_style']}\n"
            f"Aspect Ratio: {current['aspect_ratio']}\n"
            f"Existing Scene Title: {current['title']}\n"
            f"Section ID: {current['section_id']}\n"
            f"Extra instructions: {payload.instructions or 'Improve visual dynamism and clarity.'}"
        )

        result = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=AISceneItem,
        )
        parsed = result.parsed_json or {}
        updates = {
            **parsed,
            "section_id": current["section_id"],
            "dialogue_ids": current.get("dialogue_ids") or [],
            "aspect_ratio": current["aspect_ratio"],
        }
        updated = await self._sb_repo.update_scene(scene_id, updates)
        await self._rs_repo.record_cost_and_stage(
            project_id=current["project_id"],
            provider=result.provider,
            model=result.model,
            task_type=TaskType.STRUCTURE.value,
            input_units=result.input_units,
            output_units=result.output_units,
            estimated_cost_usd=result.estimated_cost_usd,
        )
        return SceneResponse(**updated)
