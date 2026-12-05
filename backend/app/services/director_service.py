"""Autonomous AI Director: skill selection, multi-skill creative direction, and pipeline binding."""

from __future__ import annotations

import logging
from typing import Any

from app.config import Settings
from app.core.artifacts import ProjectArtifactStore, write_json_atomic
from app.core.exceptions import StudioError
from app.core.storage import StorageService
from app.providers.executor import ProviderExecutor
from app.repositories.director_repo import DirectorRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.skill_repo import SkillRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.common import ProductionStage, TaskType
from app.schemas.director import (
    DirectorPlanApproveRequest,
    DirectorPlanPayload,
    DirectorPlanRequest,
    DirectorPlanResponse,
)
from app.schemas.project import ProjectCreate, ProjectUpdate
from app.schemas.skill import SkillValidationStatus
from app.schemas.storyboard import SceneVisualType, aspect_ratio_for_output_format
from app.services.project_service import CostService, ProjectService

logger = logging.getLogger(__name__)

_ENGINE_TO_VISUAL_TYPE: dict[str, SceneVisualType] = {
    "remotion": SceneVisualType.REMOTION_MOTION_GRAPHICS,
    "blender": SceneVisualType.BLENDER_3D,
    "blender_3d": SceneVisualType.BLENDER_3D,
    "ai_video": SceneVisualType.AI_VIDEO,
    "ai_image": SceneVisualType.AI_IMAGE,
    "ken_burns": SceneVisualType.AI_IMAGE,
}


class AIDirectorService:
    """Transforms topics + approved Creative Skills into executable, approval-gated production plans."""

    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        project_repo: ProjectRepository,
        rs_repo: ResearchScriptRepository,
        sb_repo: StoryboardRepository,
        skill_repo: SkillRepository,
        director_repo: DirectorRepository,
        executor: ProviderExecutor,
        artifacts: ProjectArtifactStore | None = None,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._sb_repo = sb_repo
        self._skill_repo = skill_repo
        self._director_repo = director_repo
        self._executor = executor
        self._artifacts = artifacts or ProjectArtifactStore(storage)
        self._cost_service = CostService(project_repo, settings)

    async def _resolve_compatible_skills(
        self, payload: DirectorPlanRequest
    ) -> list[dict[str, Any]]:
        if payload.selected_skill_ids:
            chosen: list[dict[str, Any]] = []
            for sid in payload.selected_skill_ids:
                sk = await self._skill_repo.get_skill(sid)
                chosen.append(sk)
            return chosen[:1] if not payload.allow_multi_skill_combination else chosen[:4]

        approved = await self._skill_repo.list_skills(status=SkillValidationStatus.APPROVED.value)
        if not approved:
            # Allow draft skills only as fallback summary list if creator hasn't approved any yet
            approved = await self._skill_repo.list_skills()
        if not approved:
            return []

        topic_words = set(payload.topic.lower().split())

        def _score(sk: dict[str, Any]) -> tuple[int, float]:
            hay = " ".join(
                [
                    str(sk.get("name", "")),
                    str(sk.get("description", "")),
                    str(sk.get("visual_style", "")),
                    str(sk.get("camera_language", "")),
                ]
            ).lower()
            overlap = sum(1 for w in topic_words if len(w) > 3 and w in hay)
            verified_bonus = len(sk.get("verified_methods") or [])
            return (overlap + verified_bonus, float(sk.get("confidence") or 0.0))

        ranked = sorted(approved, key=_score, reverse=True)
        limit = 3 if payload.allow_multi_skill_combination else 1
        return ranked[:limit]

    async def generate_plan(self, payload: DirectorPlanRequest) -> DirectorPlanResponse:
        summary = await self._cost_service.get_global_summary()
        if (
            summary.cost_tracking_enabled
            and summary.budget_exceeded
            and not payload.override_budget
        ):
            raise StudioError(
                "Monthly AI budget limit exceeded; cannot generate Director plan.",
                code="BUDGET_EXCEEDED",
                status_code=402,
                recovery_hint="Increase MONTHLY_BUDGET_USD or pass override_budget=true.",
            )

        if payload.project_id:
            project = await self._project_repo.get_project(payload.project_id)
            project_id = project["id"]
        else:
            proj_svc = ProjectService(self._project_repo, self._storage)
            created, _ = await proj_svc.create_project(
                ProjectCreate(
                    topic=payload.topic,
                    language=payload.language,
                    output_format=payload.output_format,
                    target_audience=payload.target_audience,
                    target_duration_seconds=payload.target_duration_seconds,
                    additional_instructions=payload.additional_instructions,
                    autonomous_mode=False,
                )
            )
            project_id = created.id

        skills = await self._resolve_compatible_skills(payload)
        skill_briefs = [
            {
                "id": sk["id"],
                "name": sk["name"],
                "version": sk.get("version", 1),
                "visual_style": sk.get("visual_style", ""),
                "camera_language": sk.get("camera_language", ""),
                "composition_rules": sk.get("composition_rules", []),
                "lighting_rules": sk.get("lighting_rules", []),
                "motion_graphics_techniques": sk.get("motion_graphics_techniques", []),
                "transition_rules": sk.get("transition_rules", []),
                "editing_rhythm": sk.get("editing_rhythm", ""),
                "audio_design_principles": sk.get("audio_design_principles", []),
                "remotion_templates": sk.get("remotion_templates", []),
                "blender_templates": sk.get("blender_templates", []),
                "verified_methods": sk.get("verified_methods", []),
            }
            for sk in skills
        ]

        res = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=(
                "You are an Autonomous AI Film Director. Combine multiple compatible reusable Creative Skills "
                "into an original Creative Direction, cohesive Script, and Scene-by-Scene Production Plan. "
                "For every scene choose the optimal production_engine among: 'remotion', 'blender_3d', "
                "'ai_image', 'ai_video', or 'ken_burns'. Respect copyright strictly: invent original characters, "
                "environments, and wording inspired by techniques—never copy protected characters or footage."
            ),
            user_prompt=(
                f"Topic: {payload.topic}\n"
                f"Target Audience: {payload.target_audience}\n"
                f"Language: {payload.language} | Output Format: {payload.output_format} | "
                f"Duration Target: {payload.target_duration_seconds}s\n"
                f"Additional Notes: {payload.additional_instructions}\n"
                f"Selected Reusable Skills ({len(skill_briefs)}):\n{skill_briefs}"
            ),
            response_schema=DirectorPlanPayload,
        )
        parsed = res.parsed_json or {}
        plan_doc = await self._director_repo.create_plan(
            {
                "project_id": project_id,
                "topic": payload.topic[:300],
                "target_audience": payload.target_audience,
                "status": "awaiting_approval",
                "selected_skills": [
                    {"id": sk["id"], "name": sk["name"], "version": sk.get("version", 1)}
                    for sk in skills
                ],
                "creative_direction": parsed.get("creative_direction", ""),
                "target_audience_profile": parsed.get(
                    "target_audience_profile", payload.target_audience
                ),
                "hook_strategy": parsed.get("hook_strategy", ""),
                "visual_language": parsed.get("visual_language", ""),
                "audio_and_music_direction": parsed.get("audio_and_music_direction", ""),
                "script_title": parsed.get("script_title", payload.topic[:80]),
                "script_hook": parsed.get("script_hook", ""),
                "script_sections": parsed.get("script_sections", []),
                "scenes": parsed.get("scenes", []),
                "regeneration_attempts": 0,
            }
        )
        proj_dir = self._storage.ensure_project_dir(project_id)
        write_json_atomic(proj_dir / "director_plan.json", plan_doc)
        self._artifacts.append_log(
            project_id,
            f"[Director] Generated plan {plan_doc['id'][:8]} combining {len(skills)} skill(s) (awaiting approval).",
        )
        return DirectorPlanResponse(**plan_doc)

    async def get_plan(self, plan_id: str) -> DirectorPlanResponse:
        return DirectorPlanResponse(**(await self._director_repo.get_plan(plan_id)))

    async def get_project_plan(self, project_id: str) -> DirectorPlanResponse | None:
        doc = await self._director_repo.get_latest_plan_for_project(project_id)
        return DirectorPlanResponse(**doc) if doc else None

    async def approve_plan(
        self, plan_id: str, payload: DirectorPlanApproveRequest
    ) -> DirectorPlanResponse:
        plan = await self._director_repo.get_plan(plan_id)
        if not payload.approve:
            updated = await self._director_repo.update_plan(plan_id, {"status": "rejected"})
            return DirectorPlanResponse(**updated)

        project_id = plan["project_id"]
        project = await self._project_repo.get_project(project_id)

        # Hydrate approved Research (synthesized baseline from Creative Direction), Script, and Storyboard cleanly
        existing_rs = await self._rs_repo.get_latest_research(project_id)
        if existing_rs is None:
            saved_rs, _ = await self._rs_repo.save_research(
                project_id=project_id,
                doc_fields={
                    "overview": plan["creative_direction"],
                    "important_facts": [
                        {
                            "claim": plan["hook_strategy"] or plan["creative_direction"],
                            "verification_status": "verified",
                            "source_urls": [],
                        }
                    ],
                    "timeline": [],
                    "key_people_and_orgs": [],
                    "interesting_discoveries": [plan["visual_language"]],
                    "supporting_evidence": [plan["hook_strategy"] or plan["creative_direction"]],
                    "potential_controversies": [],
                    "important_caveats": [],
                    "rejected_source_urls": [],
                    "status": "approved",
                    "approved_at": plan.get("updated_at"),
                    "provider": "ai_director",
                    "model": "director-plan-v1",
                    "fallback_used": False,
                    "estimated_cost_usd": 0.0,
                },
                sources=[],
            )
            research_id = saved_rs["id"]
            await self._rs_repo.update_project_stage(project_id, ProductionStage.SCRIPT.value)
        else:
            research_id = existing_rs[0]["id"]

        sections = plan.get("script_sections") or []
        full_text = "\n\n".join(str(s.get("narration_text", "")) for s in sections).strip()
        full_words = sum(len(str(s.get("narration_text", "")).split()) for s in sections)
        est_dur = sum(int(s.get("estimated_duration_seconds") or 10) for s in sections)
        target_dur = int(project.get("target_duration_seconds") or est_dur or 60)
        script_doc = await self._rs_repo.save_script(
            project_id=project_id,
            script_fields={
                "research_id": research_id,
                "title": plan["script_title"],
                "video_premise": plan["creative_direction"],
                "hook": plan["script_hook"],
                "story_outline": [s.get("title", "") for s in sections],
                "sections": sections,
                "music_cues": [plan.get("audio_and_music_direction", "")],
                "sfx_cues": [],
                "language": project.get("language", "English"),
                "hinglish_script_style": "roman",
                "full_text": full_text,
                "word_count": full_words,
                "estimated_duration_seconds": est_dur,
                "target_duration_seconds": target_dur,
                "duration_fit_note": "Planned to fit target duration via AI Director.",
                "status": "approved",
                "approved_at": plan.get("updated_at"),
                "provider": "ai_director",
                "model": "director-plan-v1",
                "fallback_used": False,
                "estimated_cost_usd": 0.0,
            },
            change_summary=f"Approved AI Director plan {plan_id[:8]}",
        )

        # Save Director scenes cleanly into StoryboardRepository so Asset/Remotion/Blender/Render reuse them
        aspect = aspect_ratio_for_output_format(project.get("output_format", "YouTube 16:9"))
        sb_scenes: list[dict[str, Any]] = []
        for idx, sc in enumerate(plan.get("scenes") or []):
            engine = str(sc.get("production_engine") or "ai_image").lower()
            vtype = _ENGINE_TO_VISUAL_TYPE.get(engine, SceneVisualType.AI_IMAGE)
            sb_scenes.append(
                {
                    "title": sc.get("title") or f"Scene {idx + 1}",
                    "duration_seconds": int(sc.get("duration_seconds") or 6),
                    "section_id": sc.get("section_id") or "core",
                    "dialogue_ids": [],
                    "characters": [],
                    "visual_type": vtype.value,
                    "visual_description": f"{sc.get('visual_prompt', '')} ({sc.get('style_notes', '')})".strip(),
                    "visual_prompt": sc.get("visual_prompt")
                    or sc.get("title")
                    or "Cinematic visual",
                    "character_reference": "",
                    "camera_movement": sc.get("camera_movement") or "push_in",
                    "camera_angle": "Eye-level",
                    "animation_type": "Motion graphics"
                    if vtype == SceneVisualType.REMOTION_MOTION_GRAPHICS
                    else "Camera motion",
                    "lighting": sc.get("style_notes") or "Cinematic balanced studio key light",
                    "environment": plan.get("visual_language") or "Studio visual environment",
                    "background_music": plan.get("audio_and_music_direction")
                    or "Modern underscore",
                    "sound_effects": ["whoosh"],
                    "transition": sc.get("transition_to_next") or "crossfade",
                    "aspect_ratio": aspect,
                    "approval_status": "approved",
                    "production_decision_reason": (
                        f"AI Director routed scene via '{engine}' combining skill(s): "
                        f"{', '.join(sc.get('applied_skill_names') or ['Creative Direction'])}"
                    ),
                }
            )
        await self._sb_repo.save_storyboard_and_scenes(
            project_id=project_id,
            storyboard_fields={
                "script_id": script_doc["id"],
                "status": "approved",
                "approved_at": plan.get("updated_at"),
                "provider": "ai_director",
                "model": "director-plan-v1",
                "fallback_used": False,
                "estimated_cost_usd": 0.0,
                "director_plan_id": plan_id,
            },
            scenes_payload=sb_scenes,
            preserve_locked=False,
        )

        updated = await self._director_repo.update_plan(plan_id, {"status": "approved"})
        await self._project_repo.update_project(
            project_id,
            ProjectUpdate(
                additional_instructions=(
                    f"[AI Director Direction] {plan['creative_direction']}\n"
                    f"Visual Language: {plan['visual_language']}\n"
                    f"Audio/Music: {plan['audio_and_music_direction']}"
                )
            ),
        )
        self._artifacts.append_log(
            project_id,
            f"[Director] Approved plan {plan_id[:8]} -> script & {len(sb_scenes)} storyboard scene(s) locked.",
        )
        return DirectorPlanResponse(**updated)
