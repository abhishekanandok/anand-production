"""Multimodal reference scene analysis and Creative Skill extraction + versioning service."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.artifacts import write_json_atomic
from app.core.exceptions import ProviderConfigurationError, StudioError
from app.core.storage import StorageService
from app.providers.base import AICapability
from app.providers.blender.runner import BLENDER_TEMPLATE_CATALOG
from app.providers.executor import ProviderExecutor
from app.providers.registry import ProviderRegistry
from app.repositories.reference_repo import ReferenceRepository
from app.repositories.skill_repo import SkillRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.common import TaskType, utc_now
from app.schemas.reference import ReferenceProcessingStatus
from app.schemas.skill import (
    AnalyzedSceneObservations,
    CreativeSkillResponse,
    CreativeSkillVersionResponse,
    ExtractedSkillsBatch,
    ReferenceAnalysisArtifact,
    ReferenceAnalyzeRequest,
    SkillApprovalRequest,
    SkillComparisonResponse,
    SkillExtractRequest,
    SkillUpdateRequest,
    SkillValidationStatus,
)
from app.services.project_service import CostService

logger = logging.getLogger(__name__)

_KNOWN_REMOTION_TEMPLATES = frozenset(
    {"kinetic_text", "diagram", "chart", "timeline", "map", "ui_demo", "infographic"}
)
_KNOWN_CAMERA_MOVEMENTS = frozenset({"push_in", "pull_out", "pan", "tilt", "drift"})


def _check_budget_available(summary: Any, override_budget: bool) -> None:
    if summary.cost_tracking_enabled and summary.budget_exceeded and not override_budget:
        raise StudioError(
            "Monthly AI budget limit exceeded; cannot run reference analysis.",
            code="BUDGET_EXCEEDED",
            status_code=402,
            recovery_hint="Increase MONTHLY_BUDGET_USD or pass override_budget=true.",
        )


class SkillService:
    """Executes multimodal scene analysis (Phase 3) and skill extraction/versioning (Phase 4)."""

    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        ref_repo: ReferenceRepository,
        skill_repo: SkillRepository,
        project_repo: ProjectRepository,
        executor: ProviderExecutor,
        registry: ProviderRegistry,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._ref_repo = ref_repo
        self._skill_repo = skill_repo
        self._project_repo = project_repo
        self._executor = executor
        self._registry = registry
        self._cost_service = CostService(project_repo, settings)

    def _resolve_disk_path(self, rel_or_abs: str | None) -> Path | None:
        if not rel_or_abs:
            return None
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self._storage.root.parent / p)

    # --- Phase 3: Multimodal Scene Analysis ---

    async def analyze_reference(
        self, reference_id: str, payload: ReferenceAnalyzeRequest | None = None
    ) -> ReferenceAnalysisArtifact:
        req = payload or ReferenceAnalyzeRequest()
        ref = await self._ref_repo.get_video(reference_id)
        scenes = await self._ref_repo.list_scenes(reference_id)
        if not scenes:
            raise StudioError(
                "Process reference scenes and keyframes before running AI scene analysis.",
                code="SCENES_MISSING",
                status_code=422,
            )

        summary = await self._cost_service.get_global_summary()
        _check_budget_available(summary, req.override_budget)

        # Explicitly validate vision & optional video understanding capabilities
        sel = self._registry.get_task_selection(TaskType.RESEARCH)
        vision_ok, vision_msg = self._registry.supports_capability(
            sel.provider, sel.model, AICapability.VISION_ANALYSIS
        )
        if not vision_ok:
            raise ProviderConfigurationError(vision_msg, code="UNSUPPORTED_CAPABILITY")

        video_ok, video_msg = self._registry.supports_capability(
            sel.provider, sel.model, AICapability.VIDEO_UNDERSTANDING
        )
        warnings: list[str] = []
        if req.use_temporal_clips and not video_ok:
            warnings.append(
                f"Configured provider {sel.provider}/{sel.model} lacks VIDEO_UNDERSTANDING ({video_msg}); "
                "analyzing sampled keyframes cleanly without temporal clips."
            )

        await self._ref_repo.update_video(
            reference_id,
            {
                "status": ReferenceProcessingStatus.ANALYZING.value,
                "current_step": "analyzing_scenes",
                "detail": f"Analyzing {len(scenes)} scene(s) via {sel.provider}/{sel.model}...",
                "progress_pct": 15,
            },
        )

        analyzed_entries: list[dict[str, Any]] = []
        total_scenes = len(scenes)
        try:
            for idx, sc in enumerate(scenes, start=1):
                image_paths: list[Path] = []
                kf = self._resolve_disk_path(sc.get("keyframe_path"))
                if kf and kf.exists():
                    image_paths.append(kf)
                for extra_rel in sc.get("sampled_frame_paths") or []:
                    ep = self._resolve_disk_path(extra_rel)
                    if ep and ep.exists():
                        image_paths.append(ep)

                clip_path: Path | None = None
                if req.use_temporal_clips and video_ok and sc.get("needs_temporal_analysis"):
                    cand_clip = self._resolve_disk_path(sc.get("clip_path"))
                    if cand_clip and cand_clip.exists():
                        clip_path = cand_clip

                prompt = (
                    f"Reference Video: {ref['name']}\n"
                    f"Description: {ref.get('description') or ''}\n"
                    f"Scene #{sc['scene_index']} ({sc['start_seconds']:.2f}s - {sc['end_seconds']:.2f}s, "
                    f"duration {sc['duration_seconds']:.2f}s, motion_score={sc.get('motion_score', 0.0)})\n"
                    f"Dialogue/Audio Transcript Excerpt: {sc.get('transcript_excerpt') or '[No speech detected]'}\n"
                    "Inspect the keyframe(s) (and attached clip if provided) deeply across all 19 "
                    "production dimensions. Abstract techniques for ORIGINAL recreation; never propose "
                    "copying trademarks, copyrighted characters, or exact source footage."
                )
                res = await self._executor.execute_multimodal_structured(
                    system_prompt=(
                        "You are an expert Cinematographer & Motion Design Analyst. "
                        "Extract objective visual, camera, composition, lighting, animation, "
                        "typography, transition, rhythm, SFX/music, and narration-sync observations. "
                        "Never claim to have seen assets that are absent; mark confidence accurately."
                    ),
                    user_prompt=prompt,
                    response_schema=AnalyzedSceneObservations,
                    image_paths=image_paths,
                    video_path=clip_path,
                    require_video_understanding=clip_path is not None,
                )
                obs = res.parsed_json or {}
                await self._ref_repo.update_scene(sc["id"], {"analysis": obs})
                analyzed_entries.append(
                    {
                        "scene_id": sc["id"],
                        "scene_index": sc["scene_index"],
                        "start_seconds": sc["start_seconds"],
                        "end_seconds": sc["end_seconds"],
                        "transcript_excerpt": sc.get("transcript_excerpt") or "",
                        "observations": obs,
                    }
                )
                pct = 15 + int((idx / max(1, total_scenes)) * 80)
                await self._ref_repo.update_video(
                    reference_id,
                    {
                        "progress_pct": pct,
                        "detail": f"Analyzed scene {idx}/{total_scenes} ({obs.get('shot_type') or 'visual breakdown'}).",
                    },
                )
        except Exception as exc:
            await self._ref_repo.update_video(
                reference_id,
                {
                    "status": ReferenceProcessingStatus.FAILED.value,
                    "error_message": str(exc),
                    "detail": f"Analysis failed: {str(exc)[:180]}",
                },
            )
            raise

        artifact = ReferenceAnalysisArtifact(
            reference_id=reference_id,
            provider=sel.provider,
            model=sel.model,
            vision_validated=vision_ok,
            video_understanding_validated=video_ok,
            warnings=warnings,
            analyzed_scene_count=len(analyzed_entries),
            scenes=analyzed_entries,
            analyzed_at=utc_now(),
        )
        ref_dir = self._storage.ensure_reference_dir(reference_id)
        analysis_file = ref_dir / "analysis.json"
        write_json_atomic(analysis_file, artifact.model_dump(mode="json"))
        rel_analysis = str(analysis_file.relative_to(self._storage.root.parent))

        await self._ref_repo.update_video(
            reference_id,
            {
                "status": ReferenceProcessingStatus.ANALYZED.value,
                "progress_pct": 100,
                "current_step": "analyzed",
                "detail": f"Completed multimodal analysis for {len(analyzed_entries)} scene(s).",
                "analysis_artifact_path": rel_analysis,
                "error_message": None,
            },
        )
        return artifact

    async def get_reference_analysis(self, reference_id: str) -> dict[str, Any]:
        ref = await self._ref_repo.get_video(reference_id)
        rel = ref.get("analysis_artifact_path")
        path = self._resolve_disk_path(rel)
        if not path or not path.exists():
            raise StudioError(
                "Analysis artifact has not been generated yet.",
                code="ANALYSIS_NOT_READY",
                status_code=404,
            )
        import json

        return json.loads(path.read_text(encoding="utf-8"))

    # --- Phase 4: Creative Skill Extraction & Versioned Library ---

    def _verify_executable_templates(
        self, candidate: dict[str, Any]
    ) -> tuple[list[str], list[str], list[str]]:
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
        # Validate any camera preset mentions strictly against FFmpeg Ken Burns presets
        cam = str(candidate.get("camera_language") or "").lower()
        for preset in sorted(_KNOWN_CAMERA_MOVEMENTS):
            if preset in cam:
                entry = f"Verified FFmpeg camera motion preset '{preset}'"
                if entry not in verified:
                    verified.append(entry)
        return remotion_valid, blender_valid, verified

    async def extract_skills(
        self, reference_id: str, payload: SkillExtractRequest | None = None
    ) -> list[CreativeSkillResponse]:
        req = payload or SkillExtractRequest()
        ref = await self._ref_repo.get_video(reference_id)
        scenes = await self._ref_repo.list_scenes(reference_id)
        analyzed = [s for s in scenes if s.get("analysis")]
        if not analyzed:
            raise StudioError(
                "Run AI scene analysis before extracting reusable creative skills.",
                code="ANALYSIS_REQUIRED",
                status_code=422,
            )

        summary = await self._cost_service.get_global_summary()
        _check_budget_available(summary, req.override_budget)

        scene_digest = [
            {
                "scene_index": s["scene_index"],
                "duration": s["duration_seconds"],
                "transcript": s.get("transcript_excerpt") or "",
                "analysis": s["analysis"],
            }
            for s in analyzed[:12]
        ]
        res = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=(
                "You extract reusable, copyright-safe Video Production Skills from analyzed reference scenes. "
                "NEVER copy trademarks, protected characters, or exact footage. "
                "Strictly distinguish 3 layers in every skill: "
                "(1) observed_characteristics (concrete visual patterns observed across scenes), "
                "(2) inferred_techniques (creative principles inferred from those patterns), "
                "(3) verified_methods (only concrete bindings to Remotion templates: "
                "kinetic_text, diagram, chart, timeline, map, ui_demo, infographic; Blender templates: "
                "black_hole, space_environment, science_lab, historical_environment, abstract_data_viz, character_stage; "
                "or FFmpeg Ken Burns presets push_in, pull_out, pan, tilt, drift)."
            ),
            user_prompt=(
                f"Reference Title: {ref['name']}\n"
                f"Description: {ref.get('description') or ''}\n"
                f"Creator Focus: {req.focus_notes or 'Extract distinct reusable storytelling/visual/motion skills'}\n"
                f"Analyzed Scenes:\n{scene_digest}"
            ),
            response_schema=ExtractedSkillsBatch,
        )
        batch = (res.parsed_json or {}).get("skills") or []
        created: list[CreativeSkillResponse] = []
        for cand in batch:
            rem_valid, bl_valid, verified = self._verify_executable_templates(cand)
            saved = await self._skill_repo.create_skill(
                {
                    **cand,
                    "remotion_templates": rem_valid,
                    "blender_templates": bl_valid,
                    "verified_methods": verified,
                    "validation_status": SkillValidationStatus.DRAFT.value,
                    "source_references": [
                        {
                            "reference_id": reference_id,
                            "reference_name": ref["name"],
                        }
                    ],
                    "feedback_notes": [],
                },
                change_note=f"Extracted draft from reference '{ref['name']}'",
            )
            created.append(CreativeSkillResponse(**saved))
        return created

    async def list_skills(
        self,
        *,
        status: str | None = None,
        q: str | None = None,
        reference_id: str | None = None,
    ) -> list[CreativeSkillResponse]:
        docs = await self._skill_repo.list_skills(
            status=status, query=q, reference_id=reference_id
        )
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
            {
                "validation_status": payload.status.value,
                "feedback_notes": notes,
            },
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
        merged_preview = {**cur, **raw_updates}
        rem_valid, bl_valid, verified = self._verify_executable_templates(merged_preview)
        raw_updates["remotion_templates"] = rem_valid
        raw_updates["blender_templates"] = bl_valid
        raw_updates["verified_methods"] = verified

        # Never silently mutate an already approved skill without bumping immutable version
        was_approved = cur.get("validation_status") == SkillValidationStatus.APPROVED.value
        updated = await self._skill_repo.update_skill(
            skill_id,
            raw_updates,
            bump_version=was_approved or bool(raw_updates),
            change_note=edit_note,
        )
        return CreativeSkillResponse(**updated)

    async def compare_skills(self, skill_ids: list[str]) -> SkillComparisonResponse:
        skills = [await self.get_skill(sid) for sid in skill_ids]
        shared: list[str] = []
        if len(skills) >= 2:
            sets = [set(s.verified_methods + s.transition_rules) for s in skills]
            shared = sorted(set.intersection(*sets)) if sets else []
        combos = [
            f"Combine '{skills[0].name}' ({skills[0].camera_language[:60] or 'camera framing'}) "
            f"with '{s.name}' ({', '.join(s.remotion_templates or s.blender_templates or ['visual styling'])})"
            for s in skills[1:]
        ]
        return SkillComparisonResponse(
            skills=skills,
            shared_techniques=shared,
            complementary_combinations=combos,
        )
