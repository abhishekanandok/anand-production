"""Multimodal reference scene analysis and Creative Skill extraction + versioning service."""

from __future__ import annotations

import asyncio
import logging
import statistics
from datetime import UTC, datetime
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
from app.schemas.reference import ReferenceProcessingStatus, ReferenceVideoResponse
from app.schemas.skill import (
    GRADE_PRESETS,
    SUPPORTED_TRANSITIONS,
    AnalyzedSceneObservations,
    CreativeSkillResponse,
    CreativeSkillVersionResponse,
    ExtractedSkillsBatch,
    ReferenceAnalysisArtifact,
    ReferenceAnalyzeRequest,
    ReferencePacingStats,
    ReferenceStyleProfile,
    SkillApprovalRequest,
    SkillComparisonResponse,
    SkillExtractRequest,
    SkillUpdateRequest,
    SkillValidationStatus,
)
from app.services.project_service import CostService
from app.services.reference_service import broadcast_reference_doc, reference_doc_to_response
from app.services.style_context import normalize_style_fields, normalize_transition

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


_ANALYSIS_TASKS: dict[str, asyncio.Task[None]] = {}


def _sample_evenly(items: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
    """Keep at most `limit` items spread evenly across the whole video (not just the start)."""
    if len(items) <= limit:
        return list(items)
    step = len(items) / float(limit)
    return [items[int(i * step)] for i in range(limit)]


def compute_pacing_stats(scenes: list[dict[str, Any]]) -> ReferencePacingStats:
    durs = [float(s.get("duration_seconds") or 0.0) for s in scenes if s.get("duration_seconds")]
    if not durs:
        return ReferencePacingStats()
    total = sum(durs)
    return ReferencePacingStats(
        scene_count=len(durs),
        total_seconds=round(total, 2),
        avg_shot_seconds=round(total / len(durs), 2),
        median_shot_seconds=round(statistics.median(durs), 2),
        min_shot_seconds=round(min(durs), 2),
        max_shot_seconds=round(max(durs), 2),
        cuts_per_minute=round(len(durs) / (total / 60.0), 1) if total > 0 else 0.0,
        pct_shots_under_2s=round(100.0 * sum(1 for d in durs if d < 2.0) / len(durs), 1),
    )


def normalize_style_profile(raw: dict[str, Any]) -> dict[str, Any]:
    profile = ReferenceStyleProfile(**{k: v for k, v in raw.items() if v is not None})
    data = profile.model_dump(mode="json")
    gp = str(data.get("grade_preset") or "none").strip().lower()
    data["grade_preset"] = gp if gp in GRADE_PRESETS else "none"
    trans: list[str] = []
    for t in data.get("transitions") or []:
        n = normalize_transition(t)
        if n and n not in trans:
            trans.append(n)
    data["normalized_transitions"] = trans
    data["image_prompt_style"] = " ".join(str(data.get("image_prompt_style") or "").split())[:600]
    return data


def _merge_profile_into_master(
    cand: dict[str, Any], profile: dict[str, Any], pacing: dict[str, Any]
) -> dict[str, Any]:
    """Fill any field the LLM left empty on the master skill from the measured/holistic data."""
    out = dict(cand)

    def _fill(key: str, value: Any) -> None:
        if value not in (None, "", [], {}) and out.get(key) in (None, "", [], {}, "none"):
            out[key] = value

    _fill("animation_medium", profile.get("animation_medium"))
    _fill("character_design", profile.get("character_design"))
    for flag in ("characters_on_camera", "characters_speak_on_camera"):
        if profile.get(flag) and not out.get(flag):
            out[flag] = True
    _fill("image_prompt_style", profile.get("image_prompt_style"))
    _fill("negative_prompt", profile.get("negative_prompt"))
    _fill("grade_preset", profile.get("grade_preset"))
    _fill("preferred_transitions", profile.get("normalized_transitions"))
    _fill("preferred_visual_types", profile.get("preferred_visual_types"))
    _fill("narration_style", profile.get("narration_style"))
    _fill("hook_formula", profile.get("hook_formula"))
    _fill("script_structure", profile.get("narrative_structure"))
    _fill("signature_moves", profile.get("signature_moves"))
    _fill("do_rules", profile.get("do_rules"))
    _fill("dont_rules", profile.get("dont_rules"))
    _fill("camera_language", profile.get("camera_language"))
    _fill("visual_style", profile.get("visual_look"))
    _fill("editing_rhythm", profile.get("pacing"))
    if profile.get("lighting"):
        _fill("lighting_rules", [profile["lighting"]])
    _fill("target_shot_seconds", pacing.get("avg_shot_seconds") or None)
    return out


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

    async def _update_ref(
        self, reference_id: str, updates: dict[str, Any], *, log: str | None = None
    ) -> dict[str, Any]:
        """Persist reference progress and push it to live SSE subscribers."""
        if log:
            cur = await self._ref_repo.get_video(reference_id)
            logs = list(cur.get("recent_logs") or [])
            logs.append(f"{datetime.now(UTC).strftime('%H:%M:%S')} · {log}")
            updates = {**updates, "recent_logs": logs[-15:]}
        doc = await self._ref_repo.update_video(reference_id, updates)
        broadcast_reference_doc(self._storage, doc)
        return doc

    def _analysis_capabilities(self, req: ReferenceAnalyzeRequest) -> tuple[Any, bool, list[str]]:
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
        if (req.use_temporal_clips or req.analyze_full_video) and not video_ok:
            warnings.append(
                f"Configured provider {sel.provider}/{sel.model} lacks VIDEO_UNDERSTANDING "
                f"({video_msg}); analyzing keyframes only and synthesizing the style profile "
                "from scene observations."
            )
        return sel, video_ok, warnings

    async def _preflight_analysis(
        self, reference_id: str, req: ReferenceAnalyzeRequest
    ) -> list[dict[str, Any]]:
        await self._ref_repo.get_video(reference_id)
        scenes = await self._ref_repo.list_scenes(reference_id)
        if not scenes:
            raise StudioError(
                "Process reference scenes and keyframes before running AI scene analysis.",
                code="SCENES_MISSING",
                status_code=422,
            )
        summary = await self._cost_service.get_global_summary()
        _check_budget_available(summary, req.override_budget)
        return scenes

    async def start_analysis(
        self, reference_id: str, payload: ReferenceAnalyzeRequest | None = None
    ) -> ReferenceVideoResponse:
        """Kick off analysis as a background job; progress streams over the reference SSE feed."""
        req = payload or ReferenceAnalyzeRequest()
        scenes = await self._preflight_analysis(reference_id, req)
        self._analysis_capabilities(req)
        running = _ANALYSIS_TASKS.get(reference_id)
        if running and not running.done():
            return reference_doc_to_response(await self._ref_repo.get_video(reference_id))

        doc = await self._update_ref(
            reference_id,
            {
                "status": ReferenceProcessingStatus.ANALYZING.value,
                "current_step": "analyzing_scenes",
                "progress_pct": 2,
                "detail": f"Queued AI analysis of {len(scenes)} scene(s)...",
                "error_message": None,
            },
            log=f"Started AI style analysis ({len(scenes)} scenes)",
        )

        async def _runner() -> None:
            try:
                await self._run_analysis(reference_id, req)
            except Exception:
                logger.exception("[Reference %s] Background analysis failed", reference_id[:8])

        task = asyncio.create_task(_runner())
        _ANALYSIS_TASKS[reference_id] = task
        task.add_done_callback(lambda _t: _ANALYSIS_TASKS.pop(reference_id, None))
        return reference_doc_to_response(doc)

    async def analyze_reference(
        self, reference_id: str, payload: ReferenceAnalyzeRequest | None = None
    ) -> ReferenceAnalysisArtifact:
        """Run analysis inline and return the artifact (used by tests and scripts)."""
        req = payload or ReferenceAnalyzeRequest()
        await self._preflight_analysis(reference_id, req)
        return await self._run_analysis(reference_id, req)

    async def _analyze_one_scene(
        self,
        ref: dict[str, Any],
        sc: dict[str, Any],
        *,
        use_clip: bool,
    ) -> dict[str, Any]:
        image_paths: list[Path] = []
        kf = self._resolve_disk_path(sc.get("keyframe_path"))
        if kf and kf.exists():
            image_paths.append(kf)
        for extra_rel in sc.get("sampled_frame_paths") or []:
            ep = self._resolve_disk_path(extra_rel)
            if ep and ep.exists():
                image_paths.append(ep)

        clip_path: Path | None = None
        if use_clip and sc.get("needs_temporal_analysis"):
            cand_clip = self._resolve_disk_path(sc.get("clip_path"))
            if cand_clip and cand_clip.exists():
                clip_path = cand_clip

        prompt = (
            f"Reference Video: {ref['name']}\n"
            f"Creator notes: {ref.get('description') or ''}\n"
            f"Scene #{sc['scene_index']} ({sc['start_seconds']:.2f}s - {sc['end_seconds']:.2f}s, "
            f"duration {sc['duration_seconds']:.2f}s, motion_score={sc.get('motion_score', 0.0)})\n"
            f"Narration during this shot: {sc.get('transcript_excerpt') or '[No speech detected]'}\n"
            "Break this shot down so a different video on a NEW topic could be produced in the "
            "same style: what makes it look good (subject, framing, lens feel, lighting, colour, "
            "texture, motion, on-screen text, how it supports the narration). Abstract techniques "
            "for ORIGINAL recreation; never propose copying trademarks, people, or footage."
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
        return res.parsed_json or {}

    async def _build_style_profile(
        self,
        ref: dict[str, Any],
        scenes: list[dict[str, Any]],
        pacing: ReferencePacingStats,
        *,
        watch_full_video: bool,
    ) -> tuple[dict[str, Any], str | None]:
        """Produce the reference's holistic style DNA. Returns (profile, warning)."""
        digest_lines = []
        for sc in _sample_evenly([s for s in scenes if s.get("analysis")], 80):
            obs = sc.get("analysis") or {}
            digest_lines.append(
                f"#{sc['scene_index']} {sc['duration_seconds']:.1f}s | {obs.get('shot_type', '')} | "
                f"{obs.get('scene_summary', '')} | cam: {obs.get('camera_movement', '')} | "
                f"light: {obs.get('lighting', '')} | fx: {obs.get('visual_effects', '')} | "
                f"text: {obs.get('typography', '')} | trans: {obs.get('transitions', '')}"
            )
        transcript = str(ref.get("transcript_text") or "")[:4000]
        prompt = (
            f"Reference title: {ref['name']}\n"
            f"Creator notes: {ref.get('description') or ''}\n"
            f"Measured pacing (from detected cuts): {pacing.model_dump()}\n"
            f"Narration transcript (truncated): {transcript or '[none]'}\n"
            f"Per-shot observations:\n" + "\n".join(digest_lines) + "\n\n"
            "Produce this video's complete STYLE DNA so an autonomous studio can make a brand-new "
            "video on a completely different topic that looks, sounds and is paced the same way. "
            "FIRST identify animation_medium precisely (e.g. '3D Pixar-style cartoon "
            "animation', '2D flat vector cartoon', 'anime', 'photoreal live-action "
            "documentary', 'motion-graphics explainer'), whether characters appear on camera "
            "(characters_on_camera) and whether they SPEAK on camera with moving lips "
            "(characters_speak_on_camera), and describe the character_design language "
            "(proportions, faces, outfits, colours) without copying specific characters. "
            "Be concrete and production-ready: image_prompt_style must be a reusable image "
            "generation suffix (lens, lighting, palette, texture, era, rendering style) of at most "
            "60 words. grade_preset must be one of: " + ", ".join(GRADE_PRESETS) + ". "
            "transitions should use these names when they fit: "
            + ", ".join(SUPPORTED_TRANSITIONS)
            + ". preferred_visual_types should use: ai_image, ai_video, remotion_motion_graphics, "
            "infographic, timeline_animation, map_animation, data_visualization, text_animation, "
            "blender_3d, character_animation. Describe techniques, never copy the source's "
            "story, people, logos or footage."
        )
        system_prompt = (
            "You are a world-class film director, editor and colourist reverse-engineering a "
            "video's style into a reusable production recipe."
        )
        warning: str | None = None
        src = self._resolve_disk_path(ref.get("source_file_path"))
        if watch_full_video and src is not None and src.exists():
            try:
                res = await self._executor.execute_multimodal_structured(
                    system_prompt=system_prompt,
                    user_prompt=(
                        "Watch the ENTIRE attached reference video with its audio.\n" + prompt
                    ),
                    response_schema=ReferenceStyleProfile,
                    image_paths=[],
                    video_path=src,
                    require_video_understanding=True,
                    timeout_seconds=self._settings.reference_full_video_timeout_seconds,
                )
                return normalize_style_profile(res.parsed_json or {}), None
            except Exception as exc:
                warning = (
                    f"Whole-video style pass failed ({type(exc).__name__}: {str(exc)[:160]}); "
                    "style profile synthesized from per-shot observations instead."
                )
                logger.warning("[Reference %s] %s", ref["id"][:8], warning)
        res = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=system_prompt,
            user_prompt=prompt,
            response_schema=ReferenceStyleProfile,
        )
        return normalize_style_profile(res.parsed_json or {}), warning

    async def _run_analysis(
        self, reference_id: str, req: ReferenceAnalyzeRequest
    ) -> ReferenceAnalysisArtifact:
        ref = await self._ref_repo.get_video(reference_id)
        scenes = await self._ref_repo.list_scenes(reference_id)
        sel, video_ok, warnings = self._analysis_capabilities(req)

        to_analyze = [s for s in scenes if req.force_reanalyze or not s.get("analysis")]
        total = len(scenes)
        done_count = total - len(to_analyze)
        failed: list[int] = []
        await self._update_ref(
            reference_id,
            {
                "status": ReferenceProcessingStatus.ANALYZING.value,
                "current_step": "analyzing_scenes",
                "progress_pct": 5,
                "detail": (
                    f"Analyzing {len(to_analyze)} scene(s) via {sel.provider}/{sel.model}"
                    + (f" ({done_count} already analyzed)" if done_count else "")
                    + "..."
                ),
                "error_message": None,
            },
        )

        sem = asyncio.Semaphore(max(1, int(self._settings.reference_analysis_concurrency)))
        progress_lock = asyncio.Lock()

        async def _worker(sc: dict[str, Any]) -> None:
            nonlocal done_count
            async with sem:
                try:
                    obs = await self._analyze_one_scene(
                        ref, sc, use_clip=req.use_temporal_clips and video_ok
                    )
                    await self._ref_repo.update_scene(sc["id"], {"analysis": obs})
                    sc["analysis"] = obs
                except Exception as exc:
                    failed.append(int(sc["scene_index"]))
                    logger.warning(
                        "[Reference %s] Scene %s analysis failed: %s",
                        reference_id[:8],
                        sc["scene_index"],
                        exc,
                    )
            async with progress_lock:
                done_count += 1
                await self._update_ref(
                    reference_id,
                    {
                        "progress_pct": 5 + int(done_count / max(1, total) * 70),
                        "analyzed_scene_count": done_count - len(failed),
                        "detail": f"Analyzed scene {done_count}/{total}.",
                    },
                )

        try:
            await asyncio.gather(*(_worker(sc) for sc in to_analyze))
            if failed and len(failed) > max(1, total // 2):
                raise StudioError(
                    f"AI analysis failed for {len(failed)} of {total} scenes.",
                    code="ANALYSIS_FAILED",
                    status_code=502,
                    recovery_hint="Check the AI provider key/quota, then press Analyze again; "
                    "already analyzed scenes are kept.",
                )
            if failed:
                warnings.append(
                    f"{len(failed)} scene(s) could not be analyzed: {sorted(failed)[:20]}"
                )

            scenes = await self._ref_repo.list_scenes(reference_id)
            pacing = compute_pacing_stats(scenes)
            await self._update_ref(
                reference_id,
                {
                    "current_step": "style_profile",
                    "progress_pct": 80,
                    "detail": (
                        "Watching the full video to capture its overall style, pacing & sound..."
                        if req.analyze_full_video and video_ok
                        else "Synthesizing the overall style profile..."
                    ),
                    "pacing": pacing.model_dump(mode="json"),
                },
            )
            profile, profile_warning = await self._build_style_profile(
                ref,
                scenes,
                pacing,
                watch_full_video=req.analyze_full_video and video_ok,
            )
            if profile_warning:
                warnings.append(profile_warning)
        except Exception as exc:
            await self._update_ref(
                reference_id,
                {
                    "status": ReferenceProcessingStatus.FAILED.value,
                    "current_step": "failed",
                    "progress_pct": 100,
                    "error_message": str(exc),
                    "detail": f"Analysis failed: {str(exc)[:180]}",
                },
                log=f"Analysis failed: {str(exc)[:120]}",
            )
            raise

        analyzed_entries = [
            {
                "scene_id": sc["id"],
                "scene_index": sc["scene_index"],
                "start_seconds": sc["start_seconds"],
                "end_seconds": sc["end_seconds"],
                "transcript_excerpt": sc.get("transcript_excerpt") or "",
                "observations": sc.get("analysis"),
            }
            for sc in scenes
            if sc.get("analysis")
        ]
        artifact = ReferenceAnalysisArtifact(
            reference_id=reference_id,
            provider=sel.provider,
            model=sel.model,
            vision_validated=True,
            video_understanding_validated=video_ok,
            warnings=warnings,
            analyzed_scene_count=len(analyzed_entries),
            failed_scene_count=len(failed),
            scenes=analyzed_entries,
            style_profile=profile,
            pacing=pacing.model_dump(mode="json"),
            analyzed_at=utc_now(),
        )
        ref_dir = self._storage.ensure_reference_dir(reference_id)
        analysis_file = ref_dir / "analysis.json"
        write_json_atomic(analysis_file, artifact.model_dump(mode="json"))
        rel_analysis = str(analysis_file.relative_to(self._storage.root.parent))

        await self._update_ref(
            reference_id,
            {
                "status": ReferenceProcessingStatus.ANALYZED.value,
                "progress_pct": 100,
                "current_step": "analyzed",
                "detail": (
                    f"Analyzed {len(analyzed_entries)} scene(s) and captured the full style profile"
                    + (f" ({len(failed)} scene(s) skipped)" if failed else "")
                    + ". Ready to extract skills."
                ),
                "analysis_artifact_path": rel_analysis,
                "analyzed_scene_count": len(analyzed_entries),
                "style_profile": profile,
                "pacing": pacing.model_dump(mode="json"),
                "error_message": None,
            },
            log="Analysis complete",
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

        profile: dict[str, Any] = dict(ref.get("style_profile") or {})
        pacing = ref.get("pacing") or compute_pacing_stats(scenes).model_dump(mode="json")
        scene_digest = [
            {
                "scene_index": s["scene_index"],
                "duration": round(float(s["duration_seconds"]), 2),
                "narration": (s.get("transcript_excerpt") or "")[:160],
                "analysis": {
                    k: v
                    for k, v in (s.get("analysis") or {}).items()
                    if k
                    in {
                        "scene_summary",
                        "shot_type",
                        "camera_movement",
                        "composition",
                        "lighting",
                        "color_palette",
                        "visual_effects",
                        "animation_style",
                        "motion_graphics",
                        "typography",
                        "transitions",
                        "recommended_production_engine",
                    }
                },
            }
            for s in _sample_evenly(analyzed, 120)
        ]
        res = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=(
                "You extract reusable, copyright-safe Video Production Skills from an analyzed "
                "reference video so an autonomous studio can make NEW videos on ANY topic in the "
                "same style. NEVER copy the source's story, trademarks, people or footage.\n"
                "Return 3-5 skills. The FIRST skill MUST have skill_kind='master_style': the "
                "complete, self-sufficient recipe for the whole look & feel, with EVERY field "
                "filled (animation_medium, characters_on_camera, characters_speak_on_camera, "
                "character_design, image_prompt_style, negative_prompt, grade_preset, preferred_transitions, "
                "preferred_visual_types, target_shot_seconds, narration_style, hook_formula, "
                "script_structure, signature_moves, do_rules, dont_rules, camera_language, "
                "lighting_rules, composition_rules, editing_rhythm). The others have "
                "skill_kind='technique' and each isolates one reusable technique.\n"
                "Strictly distinguish 3 evidence layers: observed_characteristics (seen in the "
                "scenes), inferred_techniques (principles inferred), verified_methods (only "
                "bindings to Remotion templates kinetic_text, diagram, chart, timeline, map, "
                "ui_demo, infographic; Blender templates "
                + ", ".join(sorted(BLENDER_TEMPLATE_CATALOG))
                + "; or camera presets push_in, pull_out, pan, tilt, drift).\n"
                "grade_preset must be one of: "
                + ", ".join(GRADE_PRESETS)
                + ". preferred_transitions must use: "
                + ", ".join(SUPPORTED_TRANSITIONS)
                + "."
            ),
            user_prompt=(
                f"Reference Title: {ref['name']}\n"
                f"Creator notes: {ref.get('description') or ''}\n"
                f"Creator Focus: {req.focus_notes or 'Capture the complete reproducible style'}\n"
                f"Measured pacing: {pacing}\n"
                f"Whole-video style profile: {profile or '[not available]'}\n"
                f"Analyzed scenes ({len(analyzed)} total, sampled):\n{scene_digest}"
            ),
            response_schema=ExtractedSkillsBatch,
        )
        batch = list((res.parsed_json or {}).get("skills") or [])
        if batch and not any(c.get("skill_kind") == "master_style" for c in batch):
            batch[0]["skill_kind"] = "master_style"

        created: list[CreativeSkillResponse] = []
        for cand in batch:
            is_master = cand.get("skill_kind") == "master_style"
            if is_master:
                cand = _merge_profile_into_master(cand, profile, pacing)
            cand = normalize_style_fields(cand)
            rem_valid, bl_valid, verified = self._verify_executable_templates(cand)
            saved = await self._skill_repo.create_skill(
                {
                    **cand,
                    "remotion_templates": rem_valid,
                    "blender_templates": bl_valid,
                    "verified_methods": verified,
                    "style_profile": profile if is_master else {},
                    "learned_lessons": [],
                    "usage_count": 0,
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
        # Master style first so the UI can offer it as "Use this style".
        created.sort(key=lambda sk: sk.skill_kind != "master_style")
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
        raw_updates = normalize_style_fields(raw_updates)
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
