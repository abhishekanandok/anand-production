"""Phase 4 Storyboard and Scene Planning service."""

from __future__ import annotations

import logging
from typing import Any

from app.core.artifacts import ProjectArtifactStore
from app.core.exceptions import (
    BudgetExceededError,
    NotFoundError,
    StudioError,
    WorkflowPreconditionError,
)
from app.providers.blender.runner import BLENDER_TEMPLATE_CATALOG, select_best_template
from app.providers.executor import ProviderExecutor
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.common import ProductionStage, TaskType, utc_now
from app.schemas.skill import SUPPORTED_TRANSITIONS
from app.schemas.storyboard import (
    AISceneItem,
    AIStoryboardOutput,
    SceneApprovalRequest,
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
from app.services.creator_script import creator_scene_block, filter_screen_text, locked_numbers
from app.services.project_context import context_block
from app.services.project_service import CostService
from app.services.style_context import (
    MOTION_GRAPHICS_VISUAL_TYPES,
    ensure_visual_prompt,
    load_project_style,
    pick_scene_transition,
)
from app.services.timeline import build_shot_timeline, timeline_ready
from app.services.web_knowledge import source_card_text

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
        artifacts: ProjectArtifactStore | None = None,
    ) -> None:
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._cd_repo = cd_repo
        self._sb_repo = sb_repo
        self._cost_service = cost_service
        self._executor = executor
        self._artifacts = artifacts

    def _sync_artifacts(self, project_id: str, sb_resp: StoryboardResponse) -> None:
        if self._artifacts is None:
            return
        self._artifacts.write_stage_artifact(
            project_id, "storyboard.json", sb_resp.model_dump(mode="json")
        )
        for idx, sc in enumerate(sb_resp.scenes):
            self._artifacts.write_stage_artifact(
                project_id,
                f"scenes/scene-{idx + 1:03d}.json",
                sc.model_dump(mode="json"),
            )

    async def _build_response(
        self, sb: dict[str, Any], scenes: list[dict[str, Any]]
    ) -> StoryboardResponse:
        dialogues = await self._cd_repo.list_dialogues(sb["project_id"])
        valid_ids = {d["id"] for d in dialogues}
        warnings = compute_storyboard_warnings(scenes, valid_ids)
        resp = StoryboardResponse(
            **sb,
            scenes=[SceneResponse(**s) for s in scenes],
            validation_warnings=warnings,
        )
        self._sync_artifacts(sb["project_id"], resp)
        return resp

    async def generate_storyboard(
        self, project_id: str, payload: StoryboardGenerateRequest
    ) -> StoryboardResponse:
        project = await self._project_repo.get_project(project_id)
        script = await self._rs_repo.get_latest_script(project_id)
        dialogues = await self._cd_repo.list_dialogues(project_id)
        if script is None and not dialogues:
            raise WorkflowPreconditionError(
                "Generate a script or upload audio before building a storyboard.",
                code="SCRIPT_MISSING",
                recovery_hint="Create and review a script in Phase 2 (or upload audio in Mode 4) first.",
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
        logger.info(
            "[Storyboard] Planning scenes for project=%s (%s, mode=%s)...",
            project_id,
            project["output_format"],
            project.get("production_mode", "documentary"),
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
        if script is not None:
            sections_text = "\n\n".join(
                f"[section_id={s['section_id']}] {s['title']} (~{s['estimated_duration_seconds']}s)\n{s['narration_text']}"
                for s in script["sections"]
            )
            default_section_id = script["sections"][0]["section_id"]
            script_id_ref = script["id"]
        else:
            sections_text = "\n\n".join(
                f"[section_id={d['section_id']}] ({round(float(d.get('duration_seconds') or 5.0), 1)}s) {d['speaker_name']}: {d['text']}"
                for d in dialogues
            )
            default_section_id = dialogues[0]["section_id"]
            script_id_ref = "audio_to_video"
        timed_lines = timeline_ready(dialogues)
        line_label_to_id: dict[str, str] = {}
        if timed_lines:
            ordered = sorted(dialogues, key=lambda d: int(d.get("order_index") or 0))
            label_rows = []
            for n, d in enumerate(ordered, start=1):
                label = f"L{n}"
                line_label_to_id[label] = d["id"]
                label_rows.append(
                    f"{label} ({float(d['duration_seconds']):.1f}s) [{d['speaker_key']}] "
                    f"{d['speaker_name']}: {d['text']}"
                )
            sections_text = (
                f"{sections_text}\n\nTIMED VOICE LINES (already recorded; the edit follows them):\n"
                + "\n".join(label_rows)
            )
        chars_text = "\n".join(f"- {k}: {v}" for k, v in char_ref_by_key.items()) or "Narrator only"
        proj_extra = (project.get("additional_instructions") or "").strip()
        req_extra = (payload.additional_instructions or "").strip()
        combined_extra = "\n".join(x for x in (proj_extra, req_extra) if x)
        extra = (
            f"\nMaster Creative Brief / Extra Instructions:\n{combined_extra}"
            if combined_extra
            else ""
        )

        valid_blender_ids = ", ".join(sorted(BLENDER_TEMPLATE_CATALOG))
        system_prompt = (
            "You are a cinematic video director & visual planner. Maintain strong visual & character continuity across every consecutive scene. "
            "Use dynamic animated visuals so scenes NEVER look like static slides: "
            "'character_animation' (set blender_template='character_stage') when a 3D character speaks directly in the video; "
            "'blender_3d' ONLY with blender_template in ["
            + valid_blender_ids
            + "] for 3D spaces/labs/objects; "
            "'remotion_motion_graphics', 'infographic', 'data_visualization', 'timeline_animation', "
            "'map_animation', or 'ui_demo' for concepts/stats/timelines/UI; "
            "'ai_image' with dynamic camera_movement (push_in, pull_out, pan, tilt, drift) for dramatic storytelling frames preserving consistent character appearance and palette from prior scenes; "
            "and 'meme_reaction' only if humor enabled. "
            "Include camera_angle, camera_movement, character_actions, lighting, environment, on_screen_text, "
            "and production_decision_reason. When LIVE WEB KNOWLEDGE is given, set source_ref "
            "(e.g. 'K2') on every shot whose narration states that item's fact, else leave it empty."
        )
        user_prompt = (
            f"Topic: {project['topic']}\n"
            f"Production Mode: {project.get('production_mode', 'documentary')}\n"
            f"Visual Style: {project['visual_style']}\n"
            f"Aspect Ratio: {aspect}\n"
            f"Humor: {project['humor_level']} (Memes enabled: {project['meme_usage_enabled']})\n"
            f"Characters:\n{chars_text}\n\n"
            f"Script / Audio Segments:\n{sections_text}"
            f"{extra}"
        )
        style = await load_project_style(self._project_repo._db, project)
        style_brief = style.storyboard_brief()
        if style_brief:
            user_prompt = f"{user_prompt}\n\n{style_brief}"
        creator_ctx = context_block(project)
        if creator_ctx:
            user_prompt = f"{user_prompt}\n\n{creator_ctx}"
        creator = project.get("creator_script") or None
        scene_plan = creator_scene_block(creator)
        if scene_plan:
            user_prompt = f"{user_prompt}\n\n{scene_plan}"
        locked = locked_numbers(str(project.get("additional_instructions") or ""))
        if timed_lines:
            user_prompt = (
                f"{user_prompt}\n\nSHOT RULES FOR THE TIMED VOICE LINES: put line labels (L1, L2, "
                "...) in each scene's dialogue_ids. Every line appears in exactly one scene, in "
                "order, scenes in line order. Normally one scene per line; merge 2-3 consecutive "
                "short lines only when together they are under 7 seconds. For each scene EITHER "
                "show the speaker of its line(s) on screen speaking (list them in characters by "
                "speaker_key), OR show the topic's subject/action being explained as a cutaway "
                "while the line plays as voice-over (then leave the speaker out of characters). "
                f"At least a third of scenes must visibly show the subject of the video "
                f"('{project['topic']}'), not just people talking about it. Set "
                "duration_seconds to the sum of the lines' durations."
            )
        user_prompt = (
            f"{user_prompt}\n\nEvery scene MUST have a rich, self-contained visual_prompt "
            "(subject, framing, lens, lighting, palette, texture) even for motion-graphics or "
            "3D scenes, because it is also used for backgrounds and AI video. Choose each "
            "scene's transition from: " + ", ".join(SUPPORTED_TRANSITIONS) + "."
        )

        result = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=AIStoryboardOutput,
        )
        parsed = result.parsed_json or {}
        raw_scenes = parsed.get("scenes") or []

        auto_approve = bool(project.get("autonomous_mode"))
        scenes_payload: list[dict[str, Any]] = []
        for item in raw_scenes:
            sec_id = item.get("section_id") or default_section_id
            if timed_lines:
                # Map line labels (L3 / 3 / raw id) back to dialogue ids; never fall back to
                # "every line in the section", which collapses the whole edit into one shot.
                d_ids = []
                for raw in item.get("dialogue_ids") or []:
                    key = str(raw).strip()
                    label = key if key.upper().startswith("L") else f"L{key}"
                    did = line_label_to_id.get(label.upper()) or (
                        key if key in line_label_to_id.values() else None
                    )
                    if did and did not in d_ids:
                        d_ids.append(did)
            else:
                d_ids = item.get("dialogue_ids") or dialogues_by_section.get(sec_id, [])
            chars = item.get("characters") or []
            auto_ref = "; ".join(
                char_ref_by_key[k] for k in chars if k in char_ref_by_key and char_ref_by_key[k]
            )
            raw_bt = item.get("blender_template")
            if raw_bt and raw_bt not in BLENDER_TEMPLATE_CATALOG:
                if item.get("visual_type") in {"blender_3d", "character_animation"}:
                    raw_bt = select_best_template(
                        explicit_template=None,
                        visual_type=str(item.get("visual_type") or "blender_3d"),
                        description=str(item.get("visual_description") or ""),
                        environment=str(item.get("environment") or ""),
                    ).template_id
                else:
                    raw_bt = None
            scenes_payload.append(
                {
                    **item,
                    "visual_prompt": ensure_visual_prompt(item),
                    "transition": pick_scene_transition(
                        item.get("transition"), style.preferred_transitions, len(scenes_payload)
                    ),
                    "blender_template": raw_bt,
                    "dialogue_ids": d_ids,
                    "character_reference": item.get("character_reference") or auto_ref,
                    "aspect_ratio": aspect,
                    "approval_status": "approved" if auto_approve else "pending",
                    "feedback_notes": [],
                }
            )

        # On-screen text is burned in by our renderer, letter for letter: keep only what the
        # creator wrote (creator scripts) and never a drifted phone number.
        for sc in scenes_payload:
            if sc.get("on_screen_text"):
                sc["on_screen_text"] = filter_screen_text(str(sc["on_screen_text"]), creator, locked)
        # Shots that state a live-web fact carry its citation (burned in as a source card).
        knowledge = {
            str(k.get("id")): k
            for k in project.get("web_knowledge") or []
            if not k.get("stale") and k.get("url")
        }
        for sc in scenes_payload:
            ref = str(sc.pop("source_ref", "") or "").strip().upper()
            item = knowledge.get(ref)
            sc["source_card"] = source_card_text(item) if item else ""
            sc["source_url"] = str(item.get("url") or "") if item else ""
        if creator and creator.get("final_screen_text") and scenes_payload:
            # The creator's end card is the last shot's on-screen text, exactly as written.
            scenes_payload[-1]["on_screen_text"] = "\n".join(creator["final_screen_text"])

        # Keep visual types inside what the template's engine can make.
        for sc in scenes_payload:
            vt = str(sc.get("visual_type") or "ai_video")
            if style.engine == "ai_video" and vt in MOTION_GRAPHICS_VISUAL_TYPES:
                sc["visual_type"] = "ai_video"
            elif style.engine == "motion_graphics" and vt not in MOTION_GRAPHICS_VISUAL_TYPES:
                sc["visual_type"] = "remotion_motion_graphics"
            elif (
                vt in {"blender_3d", "stock_footage", "ai_image", "meme_reaction"}
                and style.template
            ):
                sc["visual_type"] = "ai_video"

        # Make every shot start/end with its spoken lines (voice track drives the edit).
        if timeline_ready(dialogues):
            on_camera_keys = (
                set()  # faceless: every line is voice-over, nobody lip-syncs
                if style.faceless
                else {c["speaker_key"] for c in characters if c.get("on_camera", True)}
            )
            scenes_payload = build_shot_timeline(
                scenes_payload, dialogues, on_camera_keys=on_camera_keys
            )
            for sc in scenes_payload:
                if any(line.get("on_camera") for line in sc.get("spoken_lines") or []):
                    speakers = {
                        line["speaker_key"] for line in sc["spoken_lines"] if line.get("on_camera")
                    }
                    sc["characters"] = sorted(set(sc.get("characters") or []) | speakers)

        sb_fields = {
            "script_id": script_id_ref,
            "status": "approved" if auto_approve else "draft",
            "approved_at": utc_now() if auto_approve else None,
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
        return await self.approve_all_scenes(project_id)

    async def approve_all_scenes(self, project_id: str) -> StoryboardResponse:
        await self._project_repo.get_project(project_id)
        pair = await self._sb_repo.get_latest_storyboard(project_id)
        if pair is None:
            raise WorkflowPreconditionError(
                "No storyboard exists yet to approve.",
                recovery_hint="Generate a storyboard first before approving.",
            )
        sb_doc, scenes = pair
        updated_scenes: list[dict[str, Any]] = []
        for sc in scenes:
            updated_scenes.append(
                await self._sb_repo.update_scene(sc["id"], {"approval_status": "approved"})
            )
        updated_sb = await self._sb_repo.update_storyboard(
            sb_doc["id"], {"status": "approved", "approved_at": utc_now()}
        )
        await self._rs_repo.update_project_stage(project_id, ProductionStage.ASSETS.value)
        if self._artifacts is not None:
            self._artifacts.append_log(
                project_id, f"Approved all {len(updated_scenes)} storyboard scene(s)."
            )
        return await self._build_response(updated_sb, updated_scenes)

    async def approve_scene(self, scene_id: str, payload: SceneApprovalRequest) -> SceneResponse:
        current = await self._sb_repo.get_scene(scene_id)
        project_id = current["project_id"]
        updates: dict[str, Any] = {"approval_status": payload.approval_status}
        if payload.feedback and payload.feedback.strip():
            notes = list(current.get("feedback_notes") or [])
            notes.append(payload.feedback.strip())
            updates["feedback_notes"] = notes
            if self._artifacts is not None:
                self._artifacts.record_feedback(
                    project_id,
                    {
                        "target_type": "scene",
                        "target_id": scene_id,
                        "action": payload.approval_status,
                        "comment": payload.feedback.strip(),
                    },
                )
        updated = await self._sb_repo.update_scene(scene_id, updates)

        pair = await self._sb_repo.get_latest_storyboard(project_id)
        if pair is not None:
            sb_doc, all_scenes = pair
            all_approved = bool(all_scenes) and all(
                s.get("approval_status", "pending") == "approved" for s in all_scenes
            )
            new_status = "approved" if all_approved else "draft"
            updated_sb = await self._sb_repo.update_storyboard(
                sb_doc["id"],
                {
                    "status": new_status,
                    "approved_at": utc_now() if all_approved else None,
                },
            )
            if all_approved:
                await self._rs_repo.update_project_stage(project_id, ProductionStage.ASSETS.value)
            await self._build_response(updated_sb, all_scenes)
        return SceneResponse(**updated)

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
        updates["approval_status"] = "pending"
        updated = await self._sb_repo.update_scene(scene_id, updates)
        pair = await self._sb_repo.get_latest_storyboard(current["project_id"])
        if pair is not None:
            await self._build_response(pair[0], pair[1])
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
            "approval_status": "pending",
        }
        updated = await self._sb_repo.update_scene(scene_id, updates)
        pair = await self._sb_repo.get_latest_storyboard(current["project_id"])
        if pair is not None:
            await self._build_response(pair[0], pair[1])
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
