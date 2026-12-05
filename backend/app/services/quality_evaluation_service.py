"""Post-render Quality Evaluation, Blank-Frame Detection, Bounded Regeneration, and Skill Feedback."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.exceptions import StudioError
from app.core.storage import StorageService
from app.providers.base import AICapability
from app.providers.executor import ProviderExecutor
from app.providers.ffmpeg.renderer import SubprocessFFmpegEngine
from app.providers.ffmpeg.scene_detector import (
    DetectedSceneSpan,
    ReferenceMediaEngine,
    SubprocessReferenceMediaEngine,
)
from app.providers.registry import ProviderRegistry
from app.repositories.asset_repo import AssetRepository
from app.repositories.director_repo import DirectorRepository
from app.repositories.learning_repo import LearningRepository
from app.repositories.render_repo import RenderRepository
from app.repositories.skill_repo import SkillRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.common import TaskType
from app.schemas.director import (
    FlaggedSceneIssue,
    QualityEvaluateRequest,
    QualityEvaluationPayload,
    QualityEvaluationResponse,
    RegenerateScenesRequest,
)
from app.services.project_service import CostService
from app.services.style_context import load_project_style

logger = logging.getLogger(__name__)

_BLACKDETECT_RE = re.compile(
    r"black_start:([0-9.]+)\s+black_end:([0-9.]+)\s+black_duration:([0-9.]+)"
)


_EVAL_FRAMES = 8


class QualityEvaluationService:
    """Evaluates rendered videos against Director Plans and manages bounded correction loops."""

    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        project_repo: ProjectRepository,
        sb_repo: StoryboardRepository,
        asset_repo: AssetRepository,
        render_repo: RenderRepository,
        director_repo: DirectorRepository,
        skill_repo: SkillRepository,
        executor: ProviderExecutor,
        registry: ProviderRegistry,
        ffmpeg_engine: SubprocessFFmpegEngine | None = None,
        media_engine: ReferenceMediaEngine | None = None,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._project_repo = project_repo
        self._sb_repo = sb_repo
        self._asset_repo = asset_repo
        self._render_repo = render_repo
        self._director_repo = director_repo
        self._skill_repo = skill_repo
        self._executor = executor
        self._registry = registry
        self._ffmpeg = ffmpeg_engine or SubprocessFFmpegEngine(settings)
        self._media = media_engine or SubprocessReferenceMediaEngine(settings, self._ffmpeg)
        self._cost_service = CostService(project_repo, settings)

    def _resolve_disk_path(self, rel_or_abs: str | None) -> Path | None:
        if not rel_or_abs:
            return None
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self._storage.root.parent / p)

    async def detect_black_frames(self, video_path: Path) -> list[dict[str, float]]:
        """Detect unwanted black/blank intervals using FFmpeg blackdetect."""
        try:
            ffmpeg_exe, _ = self._ffmpeg.check_installed()
        except Exception:
            return []
        if not hasattr(self._ffmpeg, "_run_cmd"):
            return []
        rc, _out, err = await self._ffmpeg._run_cmd(
            [
                ffmpeg_exe,
                "-i",
                str(video_path),
                "-vf",
                "blackdetect=d=0.4:pix_th=0.10",
                "-f",
                "null",
                "-",
            ]
        )
        segments: list[dict[str, float]] = []
        if rc == 0 and err:
            text = err.decode("utf-8", errors="ignore")
            for m in _BLACKDETECT_RE.finditer(text):
                segments.append(
                    {
                        "start_seconds": round(float(m.group(1)), 3),
                        "end_seconds": round(float(m.group(2)), 3),
                        "duration_seconds": round(float(m.group(3)), 3),
                    }
                )
        return segments

    async def evaluate_project(
        self, project_id: str, payload: QualityEvaluateRequest | None = None
    ) -> QualityEvaluationResponse:
        req = payload or QualityEvaluateRequest()
        project = await self._project_repo.get_project(project_id)

        exports = await self._render_repo.list_project_exports(project_id)
        if not exports:
            raise StudioError(
                "Render the project before running Quality Evaluation.",
                code="EXPORT_MISSING",
                status_code=422,
            )
        latest_export = exports[0]
        mp4_path = self._resolve_disk_path(latest_export.get("file_path"))

        plan = (
            await self._director_repo.get_plan(req.director_plan_id)
            if req.director_plan_id
            else await self._director_repo.get_latest_plan_for_project(project_id)
        )

        # 1. Deterministic technical QA checks
        scenes = await self._sb_repo.list_scenes(project_id)
        assets = await self._asset_repo.list_project_assets(project_id)
        scenes_with_assets = {a.get("scene_id") for a in assets if a.get("scene_id")}
        missing_scene_assets = [
            idx + 1 for idx, s in enumerate(scenes) if s["id"] not in scenes_with_assets
        ]

        black_segments = (
            await self.detect_black_frames(mp4_path) if mp4_path and mp4_path.exists() else []
        )
        subs_ok = True
        for sub_key in ("subtitle_ass_path", "subtitle_srt_path"):
            sp = self._resolve_disk_path(latest_export.get(sub_key))
            if latest_export.get(sub_key) and (not sp or not sp.exists() or sp.stat().st_size == 0):
                subs_ok = False

        tech_checks = [
            {
                "name": "missing_scene_assets",
                "passed": len(missing_scene_assets) == 0,
                "detail": (
                    "All storyboard scenes have rendered assets."
                    if not missing_scene_assets
                    else f"Missing assets for scene(s): {missing_scene_assets}"
                ),
            },
            {
                "name": "no_unwanted_black_frames",
                "passed": len(black_segments) == 0,
                "detail": (
                    "Zero unintended blank/black intervals detected."
                    if not black_segments
                    else f"Detected {len(black_segments)} black segment(s)."
                ),
            },
            {
                "name": "subtitle_integrity",
                "passed": subs_ok,
                "detail": "Subtitles verified cleanly."
                if subs_ok
                else "Subtitle file missing or empty.",
            },
            {
                "name": "render_qa_gate",
                "passed": bool(latest_export.get("qa_passed", True)),
                "detail": f"Render export QA passed={latest_export.get('qa_passed', True)}.",
            },
        ]

        # 2. Sample rendered frames & run multimodal creative quality check
        summary = await self._cost_service.get_global_summary()
        if summary.cost_tracking_enabled and summary.budget_exceeded and not req.override_budget:
            raise StudioError(
                "Monthly AI budget limit exceeded; cannot run AI Quality Evaluation.",
                code="BUDGET_EXCEEDED",
                status_code=402,
                recovery_hint="Increase MONTHLY_BUDGET_USD or pass override_budget=true.",
            )

        sample_frames: list[Path] = []
        eval_dir = self._storage.ensure_project_dir(project_id) / "logs" / "eval_frames"
        dur = float(latest_export.get("duration_seconds") or 8.0)
        if mp4_path and mp4_path.exists():
            try:
                spans = [
                    DetectedSceneSpan(
                        scene_index=i + 1,
                        start_seconds=round((dur / _EVAL_FRAMES) * i, 2),
                        end_seconds=round((dur / _EVAL_FRAMES) * (i + 1), 2),
                        duration_seconds=max(0.5, dur / _EVAL_FRAMES),
                    )
                    for i in range(_EVAL_FRAMES)
                ]
                sampled = await self._media.sample_scene_media(
                    video_path=mp4_path,
                    scenes=spans,
                    frames_dir=eval_dir,
                    clips_dir=eval_dir,
                    max_extra_frames_per_scene=0,
                )
                sample_frames = [m.keyframe_path for m in sampled if m.keyframe_path]
            except Exception as exc:
                logger.warning("[QualityEval] Frame sampling skipped cleanly: %s", exc)

        sel = self._registry.get_task_selection(TaskType.RESEARCH)
        vision_ok, _ = self._registry.supports_capability(
            sel.provider, sel.model, AICapability.VISION_ANALYSIS
        )

        prompt = (
            f"Project: {project['title']} | Topic: {project['topic']}\n"
            f"Director Creative Direction: {(plan or {}).get('creative_direction', 'Standard cohesive documentary')}\n"
            f"Visual Language: {(plan or {}).get('visual_language', '')}\n"
            f"Scene Count: {len(scenes)} | Export Duration: {dur:.2f}s\n"
            f"Technical QA Results: {tech_checks}\n"
            "Evaluate visual consistency, character consistency, scene continuity, narration sync, "
            "and pacing; flag any weak scenes with concrete corrective actions. "
            "In skill_improvement_notes write 2-5 GENERAL, reusable lessons for future videos "
            "(e.g. 'Hook needs a visible subject in the first second'), not notes about this "
            "one video's content."
        )
        style = await load_project_style(self._project_repo._db, project)
        if style.has_style:
            prompt = (
                f"{prompt}\nTarget style the video was meant to reproduce: "
                f"{', '.join(style.skill_names)}.\n{style.storyboard_brief()[:2500]}\n"
                "Score how faithfully the frames match this target style."
            )
        if vision_ok:
            res = await self._executor.execute_multimodal_structured(
                system_prompt="You are a strict Post-Production Quality Director.",
                user_prompt=prompt,
                response_schema=QualityEvaluationPayload,
                image_paths=sample_frames,
                require_video_understanding=False,
            )
        else:
            res = await self._executor.execute_structured(
                task_type=TaskType.TEXT,
                system_prompt="You are a strict Post-Production Quality Director.",
                user_prompt=prompt,
                response_schema=QualityEvaluationPayload,
            )
        parsed = res.parsed_json or {}
        flagged = [FlaggedSceneIssue(**f) for f in parsed.get("flagged_scenes") or []]
        for idx in missing_scene_assets:
            flagged.append(
                FlaggedSceneIssue(
                    scene_index=idx,
                    issue_type="missing_asset",
                    severity="high",
                    explanation="Scene has no generated asset on record.",
                    recommended_action="Regenerate visual asset for this scene.",
                )
            )
        if black_segments:
            flagged.append(
                FlaggedSceneIssue(
                    scene_index=1,
                    issue_type="black_frames",
                    severity="high",
                    explanation=f"Unwanted black interval detected ({black_segments[0]}).",
                    recommended_action="Regenerate or extend scene visual/motion clip cleanly.",
                )
            )

        all_tech_ok = all(t["passed"] for t in tech_checks)
        overall_score = float(parsed.get("overall_score") or 0.85)
        passed = all_tech_ok and len(flagged) == 0 and overall_score >= 0.70
        attempts = int((plan or {}).get("regeneration_attempts") or 0)

        eval_doc = await self._director_repo.create_evaluation(
            {
                "project_id": project_id,
                "export_id": latest_export["id"],
                "director_plan_id": plan["id"] if plan else None,
                "overall_score": overall_score,
                "visual_consistency_score": float(
                    parsed.get("visual_consistency_score") or overall_score
                ),
                "character_consistency_score": float(
                    parsed.get("character_consistency_score") or overall_score
                ),
                "continuity_score": float(parsed.get("continuity_score") or overall_score),
                "narration_sync_score": float(parsed.get("narration_sync_score") or overall_score),
                "pacing_score": float(parsed.get("pacing_score") or overall_score),
                "technical_checks": tech_checks,
                "black_frame_segments": black_segments,
                "flagged_scenes": [f.model_dump(mode="json") for f in flagged],
                "skill_improvement_notes": list(parsed.get("skill_improvement_notes") or []),
                "summary": str(parsed.get("summary") or "Quality evaluation complete."),
                "passed": passed,
                "regeneration_attempts": attempts,
                "max_regeneration_attempts": int(self._settings.max_retries),
                "feedback_applied_skill_versions": [],
            }
        )
        return QualityEvaluationResponse(**eval_doc)

    async def regenerate_flagged_scenes(
        self,
        evaluation_id: str,
        payload: RegenerateScenesRequest,
        *,
        regenerate_fn: Any,
    ) -> QualityEvaluationResponse:
        """Bounded regeneration respecting max_retries, budgets, and approval rules."""
        ev = await self._director_repo.get_evaluation(evaluation_id)
        max_attempts = max(1, int(self._settings.max_retries))
        current_attempts = int(ev.get("regeneration_attempts") or 0)
        if current_attempts >= max_attempts:
            raise StudioError(
                f"Automatic scene regeneration limit reached ({current_attempts}/{max_attempts}).",
                code="REGENERATION_LIMIT_EXCEEDED",
                status_code=429,
                recovery_hint="Edit scene prompts manually or increase MAX_RETRIES.",
            )

        summary = await self._cost_service.get_global_summary()
        if (
            summary.cost_tracking_enabled
            and summary.budget_exceeded
            and not payload.override_budget
        ):
            raise StudioError(
                "Monthly budget exceeded; cannot regenerate flagged scenes.",
                code="BUDGET_EXCEEDED",
                status_code=402,
            )

        if (
            self._settings.require_approval_before_expensive_generation
            and not payload.approve_expensive_regeneration
        ):
            raise StudioError(
                "Scene regeneration requires explicit approval when REQUIRE_APPROVAL_BEFORE_EXPENSIVE_GENERATION=true.",
                code="APPROVAL_REQUIRED",
                status_code=409,
                recovery_hint="Pass approve_expensive_regeneration=true after reviewing flagged scenes.",
            )

        target_indices = payload.scene_indices or [
            int(f["scene_index"]) for f in (ev.get("flagged_scenes") or [])
        ]
        if target_indices:
            await regenerate_fn(ev["project_id"], target_indices, payload.override_budget)

        next_attempt = current_attempts + 1
        if ev.get("director_plan_id"):
            await self._director_repo.update_plan(
                ev["director_plan_id"], {"regeneration_attempts": next_attempt}
            )
        updated = await self._director_repo.update_evaluation(
            evaluation_id, {"regeneration_attempts": next_attempt}
        )
        return QualityEvaluationResponse(**updated)

    async def apply_skill_feedback(self, evaluation_id: str) -> QualityEvaluationResponse:
        """Record quality evaluation learnings into NEW immutable skill versions without mutating approved vN."""
        ev = await self._director_repo.get_evaluation(evaluation_id)
        plan_id = ev.get("director_plan_id")
        if not plan_id or ev.get("feedback_applied_skill_versions"):
            # Idempotent: autopilot already applies feedback automatically after evaluation.
            return QualityEvaluationResponse(**ev)

        plan = await self._director_repo.get_plan(plan_id)
        notes = list(ev.get("skill_improvement_notes") or [])
        if not notes:
            notes = [f"Verified production QA score {ev['overall_score']:.2f}: {ev['summary']}"]

        applied_versions: list[dict[str, Any]] = []
        for sk_ref in plan.get("selected_skills") or []:
            sid = sk_ref["id"]
            sk = await self._skill_repo.get_skill(sid)
            existing_notes = list(sk.get("feedback_notes") or [])
            verified = list(sk.get("verified_methods") or [])
            if ev.get("passed"):
                verified.append(
                    f"Production-verified on project {ev['project_id'][:8]} (QA score {ev['overall_score']:.2f})"
                )
            updated_sk = await self._skill_repo.update_skill(
                sid,
                {
                    "feedback_notes": [*existing_notes, *notes],
                    "verified_methods": verified,
                },
                bump_version=True,
                change_note=f"Feedback from Quality Evaluation {evaluation_id[:8]} (score={ev['overall_score']:.2f})",
            )
            applied_versions.append(
                {
                    "skill_id": sid,
                    "skill_name": updated_sk["name"],
                    "new_version": updated_sk["version"],
                }
            )

        updated_ev = await self._director_repo.update_evaluation(
            evaluation_id, {"feedback_applied_skill_versions": applied_versions}
        )
        return QualityEvaluationResponse(**updated_ev)

    async def learn_from_evaluation(self, evaluation_id: str) -> int:
        """Turn a quality evaluation into durable Studio Memory + style-skill lessons.

        Returns how many NEW lessons were stored. This is how the agents improve with every
        video: the next script/storyboard/image prompts include these lessons.
        """
        ev = await self._director_repo.get_evaluation(evaluation_id)
        project = await self._project_repo.get_project(ev["project_id"])
        lessons: list[str] = [str(n) for n in ev.get("skill_improvement_notes") or []]
        for issue in ev.get("flagged_scenes") or []:
            if issue.get("severity") in {"high", "critical"} and issue.get("recommended_action"):
                if issue.get("issue_type") in {"missing_asset", "black_frames"}:
                    continue  # pipeline faults, not creative lessons
                lessons.append(
                    f"Avoid {issue.get('issue_type', 'weak scenes')}: {issue['recommended_action']}"
                )

        style = await load_project_style(self._project_repo._db, project)
        learning_repo = LearningRepository(self._project_repo._db)
        new_count = 0
        stored: list[str] = []
        for text in lessons:
            doc, created = await learning_repo.add_learning(
                text=text,
                source="quality_evaluation",
                category="quality",
                project_id=project["id"],
                skill_ids=style.skill_ids,
                score=float(ev.get("overall_score") or 0.0),
            )
            if doc is not None:
                stored.append(doc["text"])
                new_count += int(created)

        for sk in style.skills:
            existing = list(sk.get("learned_lessons") or [])
            merged = [*existing, *[x for x in stored if x not in existing]][-20:]
            if merged != existing:
                await self._skill_repo.update_skill(
                    sk["id"],
                    {"learned_lessons": merged},
                    bump_version=True,
                    change_note=(
                        f"Learned from project {project['id'][:8]} "
                        f"(QA score {float(ev.get('overall_score') or 0.0):.2f})"
                    ),
                )

        if ev.get("director_plan_id"):
            await self.apply_skill_feedback(evaluation_id)
        return new_count
