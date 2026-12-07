"""Autonomous YouTube-trending end-to-end video production orchestrator."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from app.config import Settings
from app.core.artifacts import ProjectArtifactStore, read_json_safe, write_json_atomic
from app.core.clock import human_date, today
from app.core.exceptions import NotFoundError, WorkflowPreconditionError
from app.core.storage import StorageService, sanitize_filename
from app.providers.blender.runner import SubprocessBlenderRunner
from app.providers.executor import ProviderExecutor
from app.providers.ffmpeg.renderer import SubprocessFFmpegEngine
from app.providers.registry import ProviderRegistry
from app.providers.remotion.runner import SubprocessRemotionRunner
from app.providers.resilience import EVENT_LISTENER, human_wait
from app.repositories.asset_repo import AssetRepository
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.director_repo import DirectorRepository
from app.repositories.metadata_repo import MetadataRepository
from app.repositories.render_repo import RenderRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.skill_repo import SkillRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.asset import AnimateImageRequest, GenerateVideoRequest, GenerateVisualRequest
from app.schemas.autopilot import (
    AIYouTubeTrendPlan,
    AutopilotRequest,
    AutopilotStatusResponse,
    StoryboardReviewRequest,
)
from app.schemas.blender_3d import Render3DSceneRequest
from app.schemas.character_dialogue import DialoguesFromScriptRequest, VoiceAlignRequest
from app.schemas.common import ProductionMode, TaskType, utc_now
from app.schemas.director import QualityEvaluateRequest
from app.schemas.metadata import (
    MetadataGenerateRequest,
    MetadataUpdateRequest,
    ThumbnailGenerateRequest,
)
from app.schemas.pipeline import PipelineStageTransitionRequest, stages_for_mode
from app.schemas.project import ProjectUpdate
from app.schemas.remotion import RemotionRenderRequest
from app.schemas.render import RenderQualityPreset, RenderRequest, SubtitleConfig
from app.schemas.research import ResearchGenerateRequest
from app.schemas.script import ScriptGenerateRequest
from app.schemas.storyboard import StoryboardGenerateRequest
from app.services.asset_service import AssetService
from app.services.blender_3d_service import Blender3DService
from app.services.character_dialogue_service import CharacterDialogueService
from app.services.metadata_service import MetadataService
from app.services.pipeline_service import PipelineService
from app.services.production_engine import ProductionEngine
from app.services.project_context import ProjectContextService
from app.services.project_service import CostService
from app.services.quality_evaluation_service import QualityEvaluationService
from app.services.remotion_scene_writer import RemotionSceneWriter
from app.services.remotion_service import RemotionService
from app.services.render_service import RenderService
from app.services.research_script_service import ResearchScriptService
from app.services.storyboard_service import StoryboardService
from app.services.style_context import load_project_style
from app.services.timeline import timeline_ready
from app.services.web_knowledge import WebKnowledgeService, wants_live_web

logger = logging.getLogger(__name__)

_AUTOPILOT_TASKS: dict[str, asyncio.Task[None]] = {}
_AUTOPILOT_STATE: dict[str, AutopilotStatusResponse] = {}
_SUBSCRIBERS: dict[str, set[asyncio.Queue[AutopilotStatusResponse]]] = {}

AUTOPILOT_STEP_LABELS: dict[str, tuple[int, str]] = {
    "ready": (0, "Ready"),
    "analyzing_youtube_trends": (1, "Analyzing YouTube Trends"),
    "research": (2, "Deep Research"),
    "script": (3, "Writing Script"),
    "voice_and_alignment": (4, "Gemini Voice & Alignment"),
    "storyboard": (5, "Storyboard Planning"),
    "storyboard_review": (5, "Waiting for your review"),
    "visual_assets": (6, "Generating Visuals & Motion"),
    "rendering": (7, "Composing Final Video"),
    "metadata": (8, "Packaging SEO & Thumbnail"),
    "completed": (8, "Completed"),
}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _notify_subscribers(project_id: str, state: AutopilotStatusResponse) -> None:
    for key in (project_id, "*"):
        for q in list(_SUBSCRIBERS.get(key, ())):
            if q.full():
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                q.put_nowait(state)
            except asyncio.QueueFull:
                pass


_REMOTION_VISUAL_TYPES = {
    "remotion_motion_graphics",
    "infographic",
    "map_animation",
    "timeline_animation",
    "data_visualization",
    "ui_demo",
}


_AI_VIDEO_SCENE_TYPES = frozenset({"ai_video", "character_animation"})


def _wants_ai_video(mode: str, visual_type: str, scene_number: int) -> bool:
    """Decide whether a still-image scene should be animated by the AI video model."""
    mode = (mode or "off").strip().lower()
    if mode == "off" or visual_type == "meme_reaction":
        return False
    if mode == "all_image_scenes":
        return True
    if visual_type in _AI_VIDEO_SCENE_TYPES:
        return True
    return mode == "hero_scenes" and scene_number == 1


class AutopilotService:
    """Runs all production stages autonomously with zero manual approval interruptions."""

    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        project_repo: ProjectRepository,
        rs_repo: ResearchScriptRepository,
        cd_repo: CharacterDialogueRepository,
        sb_repo: StoryboardRepository,
        asset_repo: AssetRepository,
        render_repo: RenderRepository,
        meta_repo: MetadataRepository,
        executor: ProviderExecutor,
        artifacts: ProjectArtifactStore | None = None,
        image_adapter_factory: Any = None,
        video_adapter_factory: Any = None,
        voice_adapter_factory: Any = None,
        transcription_adapter_factory: Any = None,
        music_adapter_factory: Any = None,
        ffmpeg_engine: Any = None,
        blender_runner: Any = None,
        remotion_runner: Any = None,
        web_fetcher: Any = None,
        director_repo: DirectorRepository | None = None,
        skill_repo: SkillRepository | None = None,
        registry: ProviderRegistry | None = None,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._cd_repo = cd_repo
        self._sb_repo = sb_repo
        self._asset_repo = asset_repo
        self._render_repo = render_repo
        self._meta_repo = meta_repo
        self._executor = executor
        self._web_fetcher = web_fetcher
        self._artifacts = artifacts or ProjectArtifactStore(storage)
        self._cost_service = CostService(project_repo, settings)
        self._image_factory = image_adapter_factory
        self._video_factory = video_adapter_factory
        self._voice_factory = voice_adapter_factory
        self._transcription_factory = transcription_adapter_factory
        self._music_factory = music_adapter_factory
        self._ffmpeg_engine = ffmpeg_engine
        self._blender_runner = blender_runner
        self._remotion_runner = remotion_runner
        self._director_repo = director_repo or DirectorRepository(project_repo._db)
        self._skill_repo = skill_repo or SkillRepository(project_repo._db)
        self._registry = registry or ProviderRegistry(settings)

    def _status_file_path(self, project_id: str):
        return self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "autopilot_status.json"
        )

    def _emit(
        self,
        project_id: str,
        *,
        step: str | None = None,
        progress_pct: int | None = None,
        detail: str | None = None,
        status: str | None = None,
        log_line: str | None = None,
    ) -> AutopilotStatusResponse:
        state = _AUTOPILOT_STATE.get(project_id)
        if state is None:
            state = AutopilotStatusResponse(
                project_id=project_id,
                status="running",
                current_step="analyzing_youtube_trends",
                completed_steps=[],
            )
            _AUTOPILOT_STATE[project_id] = state

        if status is not None:
            state.status = status
        if step is not None:
            state.current_step = step
            idx, label = AUTOPILOT_STEP_LABELS.get(step, (state.step_index, step))
            state.step_index = idx
            state.stage_label = label
        if progress_pct is not None:
            state.progress_pct = max(0, min(100, int(progress_pct)))
        if detail is not None:
            state.detail = detail
        if log_line:
            entry = f"{datetime.now(UTC).strftime('%H:%M:%S')} · {log_line}"
            state.recent_logs = [*state.recent_logs[-11:], entry]
            self._artifacts.append_log(project_id, f"[Worker] {log_line}")

        state.updated_at = _now_iso()
        snapshot = state.model_copy(deep=True)
        _AUTOPILOT_STATE[project_id] = snapshot
        try:
            write_json_atomic(self._status_file_path(project_id), snapshot.model_dump(mode="json"))
        except Exception:
            pass
        _notify_subscribers(project_id, snapshot)
        return snapshot

    @asynccontextmanager
    async def subscribe_updates(
        self, project_id: str | None = None
    ) -> AsyncIterator[asyncio.Queue[AutopilotStatusResponse]]:
        key = project_id or "*"
        q: asyncio.Queue[AutopilotStatusResponse] = asyncio.Queue(maxsize=32)
        _SUBSCRIBERS.setdefault(key, set()).add(q)
        try:
            yield q
        finally:
            subs = _SUBSCRIBERS.get(key)
            if subs is not None:
                subs.discard(q)
                if not subs:
                    _SUBSCRIBERS.pop(key, None)

    def get_status(self, project_id: str) -> AutopilotStatusResponse:
        if project_id in _AUTOPILOT_STATE:
            state = _AUTOPILOT_STATE[project_id]
        else:
            persisted = read_json_safe(self._status_file_path(project_id))
            if isinstance(persisted, dict):
                try:
                    state = AutopilotStatusResponse(**persisted)
                except Exception:
                    state = None
            else:
                state = None

        if state is None:
            return AutopilotStatusResponse(
                project_id=project_id,
                status="idle",
                current_step="ready",
                stage_label="Ready",
                detail="Waiting to start autonomous pipeline.",
                progress_pct=0,
                step_index=0,
                total_steps=8,
                completed_steps=[],
            )

        if state.status == "running":
            task = _AUTOPILOT_TASKS.get(project_id)
            if task is None or task.done():
                # Process restarted while worker was in-flight
                state = state.model_copy(
                    update={
                        "status": "failed",
                        "detail": "Worker interrupted by server restart. Click Auto-Produce to resume.",
                        "error_message": state.error_message
                        or "Worker interrupted by server restart.",
                    }
                )
        return state

    def list_active_statuses(self) -> list[AutopilotStatusResponse]:
        items: list[AutopilotStatusResponse] = []
        for pid in list(_AUTOPILOT_STATE):
            items.append(self.get_status(pid))
        items.sort(key=lambda item: item.updated_at or "", reverse=True)
        return items

    async def start_autopilot(
        self, project_id: str, payload: AutopilotRequest
    ) -> AutopilotStatusResponse:
        project = await self._project_repo.get_project(project_id)
        if not project.get("autonomous_mode"):
            await self._project_repo.update_project(project_id, ProjectUpdate(autonomous_mode=True))

        existing_task = _AUTOPILOT_TASKS.get(project_id)
        if existing_task and not existing_task.done():
            return self.get_status(project_id)

        prev_status = self.get_status(project_id)
        # A run that paused for review, was stopped or failed resumes where it was: same steps,
        # same logs, finished work reused.
        resuming_failed = prev_status.status in ("failed", "awaiting_review", "stopped")
        start_step = (
            prev_status.current_step
            if resuming_failed and prev_status.current_step in AUTOPILOT_STEP_LABELS
            else "analyzing_youtube_trends"
        )
        _, start_label = AUTOPILOT_STEP_LABELS.get(start_step, (1, "Analyzing YouTube Trends"))
        preserved_steps = list(prev_status.completed_steps) if resuming_failed else []
        preserved_logs = list(prev_status.recent_logs[-20:]) if resuming_failed else []

        state = AutopilotStatusResponse(
            project_id=project_id,
            status="running",
            current_step=start_step,
            stage_label=start_label,
            detail=(
                f"Resuming autonomous worker from {start_label}..."
                if resuming_failed
                else "Queued autonomous background worker..."
            ),
            progress_pct=max(3, prev_status.progress_pct or 3) if resuming_failed else 3,
            step_index=AUTOPILOT_STEP_LABELS.get(start_step, (1, ""))[0],
            total_steps=8,
            completed_steps=preserved_steps,
            trend_plan=prev_status.trend_plan if resuming_failed else None,
            director_plan_id=prev_status.director_plan_id if resuming_failed else None,
            recent_logs=preserved_logs,
            updated_at=_now_iso(),
        )
        _AUTOPILOT_STATE[project_id] = state
        self._emit(
            project_id,
            step=start_step,
            status="running",
            progress_pct=state.progress_pct,
            detail=state.detail,
            log_line=(
                f"Resuming autonomous worker from {start_step}"
                if resuming_failed
                else "Started autonomous worker pipeline"
            ),
        )

        if payload.run_synchronously:
            await self._execute(project_id, payload)
            return self.get_status(project_id)

        task = asyncio.create_task(self._execute(project_id, payload))
        _AUTOPILOT_TASKS[project_id] = task
        task.add_done_callback(lambda _t: _AUTOPILOT_TASKS.pop(project_id, None))
        return self.get_status(project_id)

    async def _decide_youtube_trend_strategy(self, project: dict[str, Any]) -> AIYouTubeTrendPlan:
        prompt = (
            f"Topic: {project['topic']}\n"
            f"Format: {project['output_format']} | Mode: {project.get('production_mode', 'documentary')}\n"
            f"Audience: {project.get('target_audience', 'YouTube viewers')}\n"
            f"Master Brief:\n{(project.get('additional_instructions') or '')[:3000]}"
        )
        res = await self._executor.execute_structured(
            task_type=TaskType.TEXT,
            system_prompt=(
                "You are a viral YouTube Creative Director. Decide the strongest retention hook, "
                "fast dynamic pacing, high-budget visual mix (motion graphics, 3D, cinema AI, Ken Burns), "
                "and soundtrack mood so the video outperforms standard explainers on YouTube."
            ),
            user_prompt=prompt,
            response_schema=AIYouTubeTrendPlan,
        )
        parsed = res.parsed_json or {}
        return AIYouTubeTrendPlan(
            viral_hook_angle=str(
                parsed.get("viral_hook_angle")
                or f"Lead with a dramatic question & high-contrast reveal for {project['topic']}."
            ),
            pacing_tempo=str(
                parsed.get("pacing_tempo") or "Dynamic 3-6s cuts with visual escalations"
            ),
            visual_direction=str(
                parsed.get("visual_direction")
                or "Cinematic motion graphics + Ken Burns + 3D accents"
            ),
            music_vibe=str(
                parsed.get("music_vibe") or "Emotional modern synth-orchestral underscore"
            ),
            scene_mix_guidance=str(parsed.get("scene_mix_guidance") or ""),
        )

    async def _execute(self, project_id: str, payload: AutopilotRequest) -> None:
        def _on_resilience_event(ev: dict[str, Any]) -> None:
            st = _AUTOPILOT_STATE.get(project_id)
            if st is None:
                return
            ev = {**ev, "at": _now_iso()}
            st.events = [*st.events[-199:], ev]
            verb = {
                "retry": "Retrying",
                "fallback": "Switched model for",
                "pacing": "Pacing",
                "refused": "Content refused for",
                "unavailable": "Model unavailable for",
                "recovered": "Recovered",
                "skipped": "Skipping out-of-quota model for",
                "exhausted": "Daily quota used up for",
                "rate_limited": "Per-minute limit hit for",
            }.get(ev["kind"], ev["kind"])
            delay = ev.get("delay_seconds")
            wait = f" (back in {human_wait(delay)})" if delay else ""
            self._emit(project_id, log_line=f"{verb} {ev['label']} on {ev['model']}{wait}")

        token = EVENT_LISTENER.set(_on_resilience_event)
        if _AUTOPILOT_STATE.get(project_id) is not None:
            _AUTOPILOT_STATE[project_id].started_at = _now_iso()
        try:
            await self._execute_pipeline(project_id, payload)
        except asyncio.CancelledError:
            # Stop button: everything finished so far is kept (resume reuses it).
            st = _AUTOPILOT_STATE.get(project_id)
            step = st.current_step if st else "ready"
            label = AUTOPILOT_STEP_LABELS.get(step, (0, step))[1]
            await self._cancel_project_renders(project_id)
            self._emit(
                project_id,
                status="stopped",
                detail=(
                    f"Stopped by you during {label}. Finished work is kept; press Resume to "
                    "continue from here."
                ),
                log_line=f"Stopped by you at {step}",
            )
        finally:
            EVENT_LISTENER.reset(token)

    async def _execute_pipeline(self, project_id: str, payload: AutopilotRequest) -> None:
        pipeline = PipelineService(
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            artifacts=self._artifacts,
        )
        rs_service = ResearchScriptService(
            settings=self._settings,
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            cost_service=self._cost_service,
            executor=self._executor,
            artifacts=self._artifacts,
        )
        cd_service = CharacterDialogueService(
            settings=self._settings,
            storage=self._storage,
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            cd_repo=self._cd_repo,
            cost_service=self._cost_service,
            executor=self._executor,
            voice_adapter_factory=self._voice_factory,
            transcription_adapter_factory=self._transcription_factory,
            artifacts=self._artifacts,
        )
        sb_service = StoryboardService(
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            cd_repo=self._cd_repo,
            sb_repo=self._sb_repo,
            cost_service=self._cost_service,
            executor=self._executor,
            artifacts=self._artifacts,
        )
        asset_service = AssetService(
            settings=self._settings,
            storage=self._storage,
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            sb_repo=self._sb_repo,
            asset_repo=self._asset_repo,
            cost_service=self._cost_service,
            image_adapter_factory=self._image_factory,
            video_adapter_factory=self._video_factory,
            ffmpeg_engine=self._ffmpeg_engine,
            cd_repo=self._cd_repo,
        )
        remotion_runner = self._remotion_runner or SubprocessRemotionRunner(self._settings)
        remotion_service = RemotionService(
            settings=self._settings,
            storage=self._storage,
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            sb_repo=self._sb_repo,
            cd_repo=self._cd_repo,
            asset_repo=self._asset_repo,
            executor=self._executor,
            artifacts=self._artifacts,
            remotion_runner=remotion_runner,
        )
        blender_runner = self._blender_runner or SubprocessBlenderRunner(self._settings)
        blender_service = Blender3DService(
            settings=self._settings,
            storage=self._storage,
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            sb_repo=self._sb_repo,
            cd_repo=self._cd_repo,
            asset_repo=self._asset_repo,
            blender_runner=blender_runner,
            image_adapter_factory=self._image_factory,
            artifacts=self._artifacts,
        )
        render_service = RenderService(
            settings=self._settings,
            storage=self._storage,
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            sb_repo=self._sb_repo,
            cd_repo=self._cd_repo,
            asset_repo=self._asset_repo,
            render_repo=self._render_repo,
            ffmpeg_engine=self._ffmpeg_engine,
        )
        meta_service = MetadataService(
            settings=self._settings,
            storage=self._storage,
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            asset_repo=self._asset_repo,
            meta_repo=self._meta_repo,
            cost_service=self._cost_service,
            executor=self._executor,
            image_adapter_factory=self._image_factory,
        )

        try:
            project = await self._project_repo.get_project(project_id)
            mode = str(project.get("production_mode") or ProductionMode.DOCUMENTARY.value)
            mode_order = stages_for_mode(mode)
            active_pipeline_stage: list[str | None] = [None]

            async def _sync_pipeline(
                stage: str,
                status: str,
                *,
                error_message: str | None = None,
                artifact_name: str | None = None,
            ) -> None:
                if stage not in mode_order:
                    return
                active_pipeline_stage[0] = stage if status == "running" else None
                await pipeline.transition_stage(
                    project_id,
                    PipelineStageTransitionRequest(
                        stage=stage,
                        status=status,
                        error_message=error_message,
                        artifact_name=artifact_name,
                    ),
                )

            dir_plan = (
                await self._director_repo.get_plan(payload.director_plan_id)
                if payload.director_plan_id
                else await self._director_repo.get_latest_plan_for_project(project_id)
            )
            if dir_plan and dir_plan.get("status") == "approved":
                _AUTOPILOT_STATE[project_id].director_plan_id = dir_plan["id"]

            def _complete_step(step_name: str) -> None:
                st = _AUTOPILOT_STATE[project_id]
                if step_name not in st.completed_steps:
                    st.completed_steps.append(step_name)

            # 0. Creator context: read the reference images and websites the creator attached.
            ctx_service = ProjectContextService(
                settings=self._settings,
                storage=self._storage,
                project_repo=self._project_repo,
                asset_repo=self._asset_repo,
                executor=self._executor,
                web_fetcher=self._web_fetcher,
            )
            ctx_now = await ctx_service.get_context(project_id)
            if (ctx_now.images or ctx_now.reference_urls) and not ctx_now.brief:
                self._emit(
                    project_id,
                    progress_pct=4,
                    detail=(
                        f"Reading your {len(ctx_now.images)} reference image(s) and "
                        f"{len(ctx_now.reference_urls)} website(s)..."
                    ),
                    log_line="Gathering creator context (images + websites)",
                )
                try:
                    ctx_now = await ctx_service.build_context(project_id, force=True)
                    read_ok = sum(1 for src in ctx_now.sources if src.ok)
                    self._emit(
                        project_id,
                        log_line=f"Creator context ready ({read_ok}/{len(ctx_now.sources)} sources read)",
                    )
                    for src in ctx_now.sources:
                        if not src.ok:
                            _AUTOPILOT_STATE[project_id].warnings.append(
                                f"Could not use {src.kind} {src.ref[:60]}: {src.detail[:120]}"
                            )
                except Exception as exc:  # context improves the video; it never blocks it
                    logger.warning("[Autopilot] creator context failed: %s", exc)
                    _AUTOPILOT_STATE[project_id].warnings.append(
                        "Reference images/websites could not be read; continuing without them."
                    )
                project = await self._project_repo.get_project(project_id)

            # 0b. Live internet knowledge: what is true TODAY (news, papers, stats, memes).
            if wants_live_web(project) and not project.get("web_knowledge"):
                self._emit(
                    project_id,
                    progress_pct=6,
                    detail=f"Searching the web for the latest news, papers and trends ({human_date()})...",
                    log_line=f"Live web search as of {today().isoformat()}",
                )
                try:
                    found = await WebKnowledgeService(
                        project_repo=self._project_repo, executor=self._executor
                    ).gather(project_id)
                    fresh = [k for k in found if not k.get("stale")]
                    self._emit(
                        project_id,
                        log_line=(
                            f"Live web: {len(fresh)} fresh item(s) "
                            f"({', '.join(sorted({k['kind'] for k in fresh})) or 'none'})"
                            + (f", {len(found) - len(fresh)} stale skipped" if len(found) > len(fresh) else "")
                        ),
                    )
                    if not fresh:
                        _AUTOPILOT_STATE[project_id].warnings.append(
                            "The live web search found nothing recent for this topic; the video "
                            "uses research only."
                        )
                except Exception as exc:  # fresh facts improve the video; they never block it
                    logger.warning("[Autopilot] live web knowledge failed: %s", exc)
                    _AUTOPILOT_STATE[project_id].warnings.append(
                        "Live web search failed; continuing with standard research."
                    )
                project = await self._project_repo.get_project(project_id)

            # 1. Autonomous YouTube Trend Strategy (or Director Plan strategy)
            trend_extra = ""
            saved_trend = _AUTOPILOT_STATE[project_id].trend_plan
            if dir_plan and dir_plan.get("status") == "approved":
                trend_extra = str(dir_plan.get("creative_direction") or "")
                _complete_step("youtube_trend_strategy")
                self._emit(
                    project_id,
                    progress_pct=14,
                    detail=f"Using approved AI Director plan ({len(dir_plan.get('selected_skills') or [])} skills).",
                    log_line=f"Using Director Plan {dir_plan['id'][:8]}",
                )
            elif saved_trend is not None:
                trend_extra = (
                    f"YouTube Trending Strategy: {saved_trend.viral_hook_angle}. "
                    f"Pacing: {saved_trend.pacing_tempo}. "
                    f"Visual Direction: {saved_trend.visual_direction}."
                )
                _complete_step("youtube_trend_strategy")
                self._emit(
                    project_id,
                    progress_pct=14,
                    detail=f"Reusing trend hook: {saved_trend.viral_hook_angle[:80]}",
                    log_line="Reused saved YouTube trend strategy",
                )
            elif payload.youtube_trend_strategy:
                self._emit(
                    project_id,
                    step="analyzing_youtube_trends",
                    progress_pct=8,
                    detail="Analyzing viral hooks, pacing & visual mix via Gemini...",
                    log_line="Analyzing YouTube trend strategy",
                )
                trend_plan = await self._decide_youtube_trend_strategy(project)
                _AUTOPILOT_STATE[project_id].trend_plan = trend_plan
                trend_extra = (
                    f"YouTube Trending Strategy: {trend_plan.viral_hook_angle}. "
                    f"Pacing: {trend_plan.pacing_tempo}. "
                    f"Visual Direction: {trend_plan.visual_direction}."
                )
                _complete_step("youtube_trend_strategy")
                self._emit(
                    project_id,
                    progress_pct=14,
                    detail=f"Hook selected: {trend_plan.viral_hook_angle[:80]}",
                    log_line=trend_extra,
                )

            chosen_style = await load_project_style(self._project_repo._db, project)
            if chosen_style.has_style:
                # The chosen style is injected by every stage itself (script, storyboard,
                # images, AI video, grade), so no keyword guessing is needed here.
                for sk in chosen_style.skills:
                    await self._skill_repo.update_skill(
                        sk["id"],
                        {"usage_count": int(sk.get("usage_count") or 0) + 1},
                        bump_version=False,
                    )
                self._emit(
                    project_id,
                    progress_pct=15,
                    log_line=(
                        f"Applying style: {', '.join(chosen_style.skill_names)} "
                        f"(+{len(chosen_style.lessons)} studio lessons)"
                    ),
                )
            elif not (dir_plan and dir_plan.get("status") == "approved"):
                approved_skills = await self._skill_repo.list_skills(status="approved")
                if approved_skills:
                    topic_words = set(str(project.get("topic") or "").lower().split())
                    scored_skills = sorted(
                        approved_skills,
                        key=lambda sk: (
                            sum(
                                1
                                for w in topic_words
                                if len(w) > 3
                                and w
                                in f"{sk.get('name', '')} {sk.get('description', '')} {sk.get('visual_style', '')}".lower()
                            ),
                            float(sk.get("confidence") or 0.0),
                        ),
                        reverse=True,
                    )[:2]
                    skill_notes = "; ".join(
                        f"{sk['name']} (camera: {sk.get('camera_language', '')}, "
                        f"remotion: {','.join(sk.get('remotion_templates') or [])})"
                        for sk in scored_skills
                    )
                    trend_extra = f"{trend_extra} Creative Skills: {skill_notes}".strip()
                    self._emit(
                        project_id,
                        progress_pct=15,
                        log_line=f"Applied {len(scored_skills)} Creative Skill(s): {', '.join(sk['name'] for sk in scored_skills)}",
                    )

            # 2. Research + Script (auto-approved unless audio_to_video)
            if mode != ProductionMode.AUDIO_TO_VIDEO.value:
                if "research" in mode_order:
                    await _sync_pipeline("research", "running")
                    self._emit(
                        project_id,
                        step="research",
                        progress_pct=18,
                        detail="Gathering verified topic facts & sources...",
                        log_line="Starting deep research stage",
                    )
                    if await self._rs_repo.get_latest_research(project_id) is None:
                        await rs_service.generate_research(
                            project_id,
                            ResearchGenerateRequest(
                                focus_instructions=trend_extra[:1000] if trend_extra else None,
                                override_budget=payload.override_budget,
                            ),
                        )
                    await rs_service.approve_research(project_id)
                    await _sync_pipeline("research", "completed", artifact_name="research.json")
                    _complete_step("research")
                    self._emit(
                        project_id,
                        progress_pct=26,
                        detail="Research verified & auto-approved.",
                        log_line="Research complete",
                    )

                await _sync_pipeline("script", "running")
                self._emit(
                    project_id,
                    step="script",
                    progress_pct=30,
                    detail="Writing multi-scene narrative & dialogue script...",
                    log_line="Writing script",
                )
                if await self._rs_repo.get_latest_script(project_id) is None:
                    await rs_service.generate_script(
                        project_id,
                        ScriptGenerateRequest(
                            additional_instructions=trend_extra[:950] if trend_extra else None,
                            override_budget=payload.override_budget,
                        ),
                    )
                await rs_service.approve_script(project_id)
                await _sync_pipeline("script", "completed", artifact_name="script.json")
                _complete_step("script")
                self._emit(
                    project_id,
                    progress_pct=38,
                    detail="Script approved & locked.",
                    log_line="Script complete",
                )

                # 3. Cast Dialogues & Voice + Word Alignment
                await _sync_pipeline("characters", "running")
                self._emit(
                    project_id,
                    step="voice_and_alignment",
                    progress_pct=40,
                    detail="Casting voices & extracting speaker dialogue lines...",
                    log_line="Preparing character dialogues",
                )
                dlgs = await self._cd_repo.list_dialogues(project_id)
                if not dlgs:
                    dlgs_res = await cd_service.convert_script_to_dialogues(
                        project_id, DialoguesFromScriptRequest()
                    )
                    dlgs = [d.model_dump() for d in dlgs_res.items]
                await _sync_pipeline("characters", "completed")

                if dlgs:
                    await _sync_pipeline("voice", "running")
                    pending_voices = [d for d in dlgs if not d.get("audio_file_path")]
                    if pending_voices:
                        self._emit(
                            project_id,
                            step="voice_and_alignment",
                            progress_pct=44,
                            detail=f"Synthesizing {len(pending_voices)} dialogue clip(s) via Gemini TTS...",
                            log_line=f"Synthesizing {len(pending_voices)} voice track(s)",
                        )
                        batch = await cd_service.generate_all_project_audio(
                            project_id, only_pending=True
                        )
                        if batch.failed > 0:
                            # Every TTS model already retried; give quota a minute, then once more.
                            self._emit(
                                project_id,
                                log_line=f"{batch.failed} voice line(s) failed; retrying in 60s",
                            )
                            await asyncio.sleep(60)
                            batch = await cd_service.generate_all_project_audio(
                                project_id, only_pending=True
                            )
                        if batch.failed > 0:
                            # A missing line would leave a silent gap and break picture/voice
                            # sync for the whole video, so stop here (finished lines are kept).
                            bad = [r.error for r in batch.results if r.status == "failed"]
                            raise RuntimeError(
                                f"{batch.failed} voice line(s) could not be generated "
                                f"({(bad[0] or '')[:160]}). Press Produce again to resume; "
                                "finished voice lines are reused."
                            )
                    await _sync_pipeline("voice", "completed", artifact_name="voice.json")

                    dlgs_after = await self._cd_repo.list_dialogues(project_id)
                    unaligned = [
                        d
                        for d in dlgs_after
                        if d.get("audio_file_path") and not d.get("word_timings")
                    ]
                    await _sync_pipeline("alignment", "running")
                    if unaligned:
                        self._emit(
                            project_id,
                            step="voice_and_alignment",
                            progress_pct=49,
                            detail=f"Aligning word timestamps for {len(unaligned)} track(s) via Gemini...",
                            log_line=f"Aligning word-level timestamps ({len(unaligned)} remaining)",
                        )
                        await cd_service.align_project_audio(
                            project_id, VoiceAlignRequest(override_budget=payload.override_budget)
                        )
                    await _sync_pipeline("alignment", "completed", artifact_name="voice.json")
                else:
                    await _sync_pipeline("voice", "completed")
                    await _sync_pipeline("alignment", "completed")
                _complete_step("voice_and_alignment")
                self._emit(
                    project_id,
                    progress_pct=52,
                    detail="Voice tracks & subtitle timing ready.",
                    log_line="Voice & alignment complete",
                )
            else:
                await _sync_pipeline("audio_upload", "completed")
                dlgs_audio = await self._cd_repo.list_dialogues(project_id)
                unaligned_audio = [
                    d for d in dlgs_audio if d.get("audio_file_path") and not d.get("word_timings")
                ]
                await _sync_pipeline("alignment", "running")
                if unaligned_audio:
                    await cd_service.align_project_audio(
                        project_id, VoiceAlignRequest(override_budget=payload.override_budget)
                    )
                await _sync_pipeline("alignment", "completed")

            # 4. Storyboard Planning & Auto-Approve
            await _sync_pipeline("storyboard", "running")
            self._emit(
                project_id,
                step="storyboard",
                progress_pct=55,
                detail="Planning shot-by-shot visual storyboard...",
                log_line="Generating storyboard scenes",
            )
            existing_sb = await self._sb_repo.get_latest_storyboard(project_id)
            if existing_sb is not None:
                # A storyboard planned while a voice line was missing was never locked to the
                # voice track; now that every line exists, re-plan so picture and voice sync.
                dl_now = await self._cd_repo.list_dialogues(project_id)
                if timeline_ready(dl_now) and not any(
                    sc.get("spoken_lines") for sc in existing_sb[1]
                ):
                    self._emit(
                        project_id,
                        log_line="Storyboard was not timed to the voices; re-planning shots",
                    )
                    existing_sb = None
            if existing_sb is None:
                sb_resp = await sb_service.generate_storyboard(
                    project_id,
                    StoryboardGenerateRequest(
                        additional_instructions=trend_extra[:1000] if trend_extra else None,
                        override_budget=payload.override_budget,
                    ),
                )
            else:
                sb_resp = await sb_service.approve_all_scenes(project_id)
            if sb_resp.status != "approved":
                sb_resp = await sb_service.approve_all_scenes(project_id)
            await _sync_pipeline("storyboard", "completed", artifact_name="storyboard.json")
            _complete_step("storyboard")
            self._emit(
                project_id,
                progress_pct=60,
                detail=f"Planned {len(sb_resp.scenes)} scene(s).",
                log_line=f"Storyboard ready ({len(sb_resp.scenes)} scenes)",
            )

            # 4b. Human review gate: nothing expensive (keyframes, clips, music) happens until a
            # person has checked the facts, the spoken lines and the shots.
            if await self._needs_storyboard_review(project_id):
                self._emit(
                    project_id,
                    step="storyboard_review",
                    status="awaiting_review",
                    progress_pct=60,
                    detail=(
                        "Shot plan ready. Check the facts, lines and shots, then approve or "
                        "send feedback."
                    ),
                    log_line="Paused for your review of the shot plan",
                )
                return
            await _sync_pipeline("approval", "completed")

            # 5. Intelligent Visual Asset Synthesis per Scene (Remotion / 3D / AI Image + Ken Burns)
            vis_stage = (
                "remotion_codegen" if mode == ProductionMode.MOTION_GRAPHICS.value else "visuals"
            )
            await _sync_pipeline(vis_stage, "running")
            self._emit(
                project_id,
                step="visual_assets",
                progress_pct=62,
                detail=f"Preparing visual generation across {len(sb_resp.scenes)} scene(s)...",
                log_line="Starting visual synthesis",
            )
            has_remotion = remotion_runner.find_executable() is not None
            has_blender = blender_runner.find_executable() is not None
            ffmpeg_probe = self._ffmpeg_engine or SubprocessFFmpegEngine(self._settings)
            try:
                ffmpeg_probe.check_installed()
                has_ffmpeg = True
            except Exception:
                has_ffmpeg = False

            total_scenes = max(1, len(sb_resp.scenes))
            visual_style_lower = str(project.get("visual_style") or "").lower()
            prefer_3d_speaking = (
                mode == ProductionMode.CINEMATIC_AI.value
                or "3d character" in visual_style_lower
                or "speaking" in visual_style_lower
            )
            prev_continuity = ""

            use_engine = self._settings.autopilot_ai_video_mode == "all_scenes"
            if use_engine:
                style_now = await load_project_style(self._project_repo._db, project)
                engine = ProductionEngine(
                    settings=self._settings,
                    storage=self._storage,
                    asset_service=asset_service,
                    asset_repo=self._asset_repo,
                    cd_repo=self._cd_repo,
                    image_adapter_factory=self._image_factory,
                    music_adapter_factory=self._music_factory,
                    motion_graphics_writer=RemotionSceneWriter(
                        settings=self._settings,
                        storage=self._storage,
                        executor=self._executor,
                        asset_repo=self._asset_repo,
                        rs_repo=self._rs_repo,
                        runner=remotion_runner,
                    ),
                )
                scene_docs = await self._sb_repo.list_scenes(project_id)
                st = _AUTOPILOT_STATE[project_id]
                st.scenes = [
                    {
                        "scene_id": d["id"],
                        "index": i + 1,
                        "title": d.get("title", ""),
                        "duration": float(d.get("duration_seconds") or 0),
                        "start": float(d.get("start_seconds") or 0),
                        "spoken": " ".join(
                            str(x.get("text") or "") for x in d.get("spoken_lines") or []
                        )[:200],
                        "stage": "queued",
                        "engine": (
                            "motion_graphics"
                            if style_now.wants_motion_graphics(str(d.get("visual_type") or ""))
                            else "ai_video"
                        ),
                        "image_url": None,
                        "clip_url": None,
                        "error": None,
                    }
                    for i, d in enumerate(scene_docs)
                ]
                self._emit(
                    project_id,
                    step="visual_assets",
                    progress_pct=62,
                    detail="Designing the characters for this video...",
                    log_line="Designing character reference sheets",
                )
                aspect = (scene_docs[0].get("aspect_ratio") if scene_docs else None) or "16:9"
                cast = await engine.ensure_character_sheets(project, style_now, aspect)
                _AUTOPILOT_STATE[project_id].characters = [
                    {
                        "id": c["id"],
                        "name": c["name"],
                        "role": c.get("role", ""),
                        "voice_id": c.get("voice_id"),
                        "on_camera": c.get("on_camera", True),
                        "image_url": c.get("visual_reference") or None,
                    }
                    for c in cast
                ]
                self._emit(
                    project_id,
                    progress_pct=64,
                    detail=f"Animating {len(scene_docs)} shots with AI video + composing music...",
                    log_line=(
                        f"Cast ready ({', '.join(c['name'] for c in cast)}); "
                        f"producing {len(scene_docs)} animated shots"
                    ),
                )
                done_count = {"n": 0}
                cover = {"set": bool(project.get("cover_url"))}

                async def _scene_progress(scene_id: str, update: dict[str, Any]) -> None:
                    st2 = _AUTOPILOT_STATE[project_id]
                    if not cover["set"] and update.get("image_url"):
                        # First keyframe = provisional cover until the thumbnail exists.
                        cover["set"] = True
                        try:
                            await self._project_repo.set_cover_url(
                                project_id, str(update["image_url"])
                            )
                        except Exception:
                            logger.debug("cover update failed", exc_info=True)
                    for item in st2.scenes:
                        if item["scene_id"] == scene_id:
                            if update.get("stage") in {"keyframe", "animating"} and not item.get(
                                "started_at"
                            ):
                                item["started_at"] = _now_iso()
                            if update.get("stage") in {"ready", "failed"}:
                                item["finished_at"] = _now_iso()
                            item.update(update)
                            if update.get("stage") in {"ready", "failed"}:
                                done_count["n"] += 1
                            label = item["title"]
                            break
                    else:
                        label = scene_id[:8]
                    stage = update.get("stage")
                    self._emit(
                        project_id,
                        progress_pct=64 + int(done_count["n"] / max(1, len(scene_docs)) * 22),
                        detail=f"Shot {done_count['n']}/{len(scene_docs)} done · {label}: {stage}",
                        log_line=(
                            f"Shot '{label}': {stage}"
                            + (f" ({update.get('error')})" if update.get("error") else "")
                            if stage in {"ready", "failed"}
                            else None
                        ),
                    )

                async def _music() -> None:
                    try:
                        url = await engine.generate_music(project, style_now, scene_docs)
                        _AUTOPILOT_STATE[project_id].music_url = url
                        self._emit(project_id, log_line="Background score composed (Lyria)")
                    except Exception as music_exc:
                        _AUTOPILOT_STATE[project_id].warnings.append(
                            f"Music generation failed: {str(music_exc)[:160]}"
                        )
                        self._emit(project_id, log_line="Music generation failed; continuing")

                music_task = asyncio.create_task(_music())
                failed_ids = await engine.produce_all(
                    scene_docs,
                    style_now,
                    override_budget=payload.override_budget,
                    progress=_scene_progress,
                    concurrency=self._settings.scene_production_concurrency,
                )
                await music_task
                if engine.quota_exhausted:
                    fallback_n = sum(
                        1 for x in _AUTOPILOT_STATE[project_id].scenes if x.get("fallback")
                    )
                    _AUTOPILOT_STATE[project_id].warnings.append(
                        f"Gemini Omni video quota is exhausted on this API key: {fallback_n} "
                        "shot(s) used camera motion on their keyframe instead of AI animation. "
                        "Check your quota/billing in Google AI Studio, then press Produce again "
                        "(finished shots are reused)."
                    )
                if failed_ids and len(failed_ids) == len(scene_docs):
                    raise RuntimeError("Every shot failed to generate; see the scene errors.")
                if failed_ids:
                    _AUTOPILOT_STATE[project_id].warnings.append(
                        f"{len(failed_ids)} shot(s) failed and will render as plain frames."
                    )
            else:
                for idx, sc in enumerate(sb_resp.scenes, start=1):
                    scene_pct = 62 + int((idx - 1) / total_scenes * 22)
                    vtype = sc.visual_type.value
                    if vtype in _REMOTION_VISUAL_TYPES and has_remotion:
                        self._emit(
                            project_id,
                            step="visual_assets",
                            progress_pct=scene_pct,
                            detail=f"Scene {idx}/{total_scenes}: Animating Remotion motion graphic ({sc.title})...",
                            log_line=f"Scene {idx}/{total_scenes}: Remotion ({vtype})",
                        )
                        await remotion_service.generate_scene_remotion(
                            sc.id, RemotionRenderRequest(preview_only=False)
                        )
                        prev_continuity = (
                            f"{sc.title}: {sc.environment or sc.lighting or sc.visual_description}"[
                                :180
                            ]
                        )
                        continue
                    if has_blender and (
                        vtype == "blender_3d"
                        or (vtype == "character_animation" and prefer_3d_speaking)
                    ):
                        tpl_override = (
                            "character_stage"
                            if vtype == "character_animation" and not sc.blender_template
                            else None
                        )
                        self._emit(
                            project_id,
                            step="visual_assets",
                            progress_pct=scene_pct,
                            detail=f"Scene {idx}/{total_scenes}: Rendering 3D {'speaking character' if vtype == 'character_animation' else 'animation'} ({sc.title})...",
                            log_line=f"Scene {idx}/{total_scenes}: Blender 3D ({'character_stage' if tpl_override else sc.blender_template or 'auto'})",
                        )
                        await blender_service.render_scene_3d(
                            sc.id, Render3DSceneRequest(template_id=tpl_override)
                        )
                        prev_continuity = f"{sc.title}: {sc.environment or sc.visual_description}"[
                            :180
                        ]
                        continue

                    self._emit(
                        project_id,
                        step="visual_assets",
                        progress_pct=scene_pct,
                        detail=f"Scene {idx}/{total_scenes}: Generating visual & camera motion ({sc.title})...",
                        log_line=f"Scene {idx}/{total_scenes}: AI visual + motion ({vtype})",
                    )
                    image_asset = await asset_service.generate_scene_visual(
                        sc.id,
                        GenerateVisualRequest(
                            continuity_context=prev_continuity or None,
                            override_budget=payload.override_budget,
                        ),
                    )
                    animated_with_ai = False
                    if _wants_ai_video(self._settings.autopilot_ai_video_mode, vtype, idx):
                        self._emit(
                            project_id,
                            step="visual_assets",
                            progress_pct=min(84, scene_pct + 1),
                            detail=f"Scene {idx}/{total_scenes}: Animating with AI video ({sc.title})...",
                            log_line=f"Scene {idx}/{total_scenes}: AI video clip ({vtype})",
                        )
                        try:
                            await asset_service.generate_scene_video(
                                sc.id,
                                GenerateVideoRequest(
                                    reference_asset_id=image_asset.id,
                                    use_character_reference=False,
                                    confirm_expensive=True,
                                    override_budget=payload.override_budget,
                                ),
                            )
                            animated_with_ai = True
                        except Exception as vid_exc:
                            # Degrade visibly to camera motion on the same image (same provider).
                            _AUTOPILOT_STATE[project_id].warnings.append(
                                f"AI video failed for scene {idx} ({str(vid_exc)[:140]}); "
                                "used camera motion on the still instead."
                            )
                            self._emit(
                                project_id,
                                log_line=f"Scene {idx}: AI video failed, falling back to camera motion",
                            )
                    if has_ffmpeg and not animated_with_ai:
                        self._emit(
                            project_id,
                            step="visual_assets",
                            progress_pct=min(84, scene_pct + 2),
                            detail=f"Scene {idx}/{total_scenes}: Animating camera motion ({sc.camera_movement or 'push_in'})...",
                        )
                        await asset_service.animate_scene_image(
                            sc.id,
                            AnimateImageRequest(camera_movement=sc.camera_movement),
                        )
                    prev_continuity = (
                        f"{sc.title}: {sc.environment or sc.lighting or sc.visual_description}"[
                            :180
                        ]
                    )
            await _sync_pipeline(vis_stage, "completed")
            _complete_step("visual_assets")
            self._emit(
                project_id,
                progress_pct=85,
                detail="All scene visuals & motion clips ready.",
                log_line="Visual assets complete",
            )

            # 6. Final Composition Render + QA
            await _sync_pipeline("composition", "completed")
            await _sync_pipeline("render", "running")
            self._emit(
                project_id,
                step="rendering",
                progress_pct=88,
                detail="Editing the final cut: shots, voices, music & transitions...",
                log_line="Rendering final MP4 composition",
            )
            job = await render_service.start_render(
                project_id,
                RenderRequest(
                    quality=(
                        RenderQualityPreset.DRAFT
                        if payload.preview_only
                        else RenderQualityPreset.HIGH
                    ),
                    preview_only=payload.preview_only,
                    enable_transitions=True,
                    duck_background_music=True,
                    normalize_audio=True,
                    subtitle_config=SubtitleConfig(
                        enabled=self._settings.autopilot_burn_captions,
                        style="karaoke",
                        font_name="Arial Black",
                        show_speaker_labels=False,
                    ),
                    sound_effects=self._settings.autopilot_sound_effects,
                    run_synchronously=True,
                ),
            )
            await _sync_pipeline("render", "completed")
            _complete_step("rendering")
            if job.export_id:
                st = _AUTOPILOT_STATE[project_id]
                st.export_id = job.export_id
                st.export_url = f"/api/v1/exports/{job.export_id}/download?kind=video"
            self._emit(
                project_id,
                progress_pct=94,
                detail="Final MP4 render & QA checks passed.",
                log_line=f"Final video rendered (export={job.export_id})",
            )

            # 7. SEO Packaging
            await _sync_pipeline("export", "running")
            self._emit(
                project_id,
                step="metadata",
                progress_pct=96,
                detail="Packaging YouTube title, description, tags & thumbnail...",
                log_line="Generating SEO metadata & thumbnail",
            )
            try:
                await self._meta_repo.get_metadata(project_id)
            except NotFoundError:
                await meta_service.generate_metadata(
                    project_id, MetadataGenerateRequest(override_budget=payload.override_budget)
                )
            meta_doc = await self._meta_repo.get_metadata(project_id)
            if not meta_doc.get("thumbnail_url"):
                self._emit(
                    project_id,
                    progress_pct=97,
                    detail="Designing the thumbnail / cover image...",
                    log_line="Generating thumbnail",
                )
                try:
                    await meta_service.generate_thumbnail(
                        project_id,
                        ThumbnailGenerateRequest(override_budget=payload.override_budget),
                    )
                    self._emit(project_id, log_line="Thumbnail ready")
                except Exception as exc:  # the video is done; a thumbnail can be retried later
                    logger.warning("[Autopilot] Thumbnail failed for %s: %s", project_id, exc)
                    _AUTOPILOT_STATE[project_id].warnings.append(
                        "Thumbnail could not be generated; use Regenerate in the Publish kit."
                    )
            await meta_service.update_metadata(
                project_id, MetadataUpdateRequest(approval_status="approved")
            )
            _complete_step("metadata")

            # 8. Post-Render Quality Evaluation (Phase 8)
            if payload.run_quality_evaluation:
                self._emit(
                    project_id,
                    step="metadata",
                    progress_pct=98,
                    detail="Running post-render Quality Evaluation & blank-frame checks...",
                    log_line="Evaluating rendered MP4 against creative direction",
                )
                try:
                    qe_service = QualityEvaluationService(
                        settings=self._settings,
                        storage=self._storage,
                        project_repo=self._project_repo,
                        sb_repo=self._sb_repo,
                        asset_repo=self._asset_repo,
                        render_repo=self._render_repo,
                        director_repo=self._director_repo,
                        skill_repo=self._skill_repo,
                        executor=self._executor,
                        registry=self._registry,
                        ffmpeg_engine=self._ffmpeg_engine,
                    )
                    ev = await qe_service.evaluate_project(
                        project_id,
                        QualityEvaluateRequest(
                            director_plan_id=_AUTOPILOT_STATE[project_id].director_plan_id,
                            override_budget=payload.override_budget,
                        ),
                    )
                    st = _AUTOPILOT_STATE[project_id]
                    st.quality_evaluation_id = ev.id
                    st.quality_score = ev.overall_score
                    learned = await qe_service.learn_from_evaluation(ev.id)
                    self._emit(
                        project_id,
                        log_line=(
                            f"Studio Memory: learned {learned} lesson(s) from this video "
                            f"(QA score {ev.overall_score:.2f})"
                        ),
                    )
                except Exception as eval_exc:
                    _AUTOPILOT_STATE[project_id].warnings.append(
                        f"Quality evaluation skipped: {eval_exc}"
                    )

            await pipeline.transition_stage(
                project_id,
                PipelineStageTransitionRequest(stage="export", status="completed"),
            )
            self._emit(
                project_id,
                step="completed",
                status="completed",
                progress_pct=100,
                detail="Video production complete and ready to download.",
                log_line=f"Autonomous production completed cleanly (export={_AUTOPILOT_STATE[project_id].export_id}).",
            )
        except Exception as exc:
            failed_step = _AUTOPILOT_STATE[project_id].current_step
            logger.exception("[Autopilot] Project %s failed at step %s", project_id, failed_step)
            _AUTOPILOT_STATE[project_id].error_message = str(exc)
            self._emit(
                project_id,
                status="failed",
                detail=f"Failed at {failed_step.replace('_', ' ')}: {str(exc)[:180]}",
                log_line=f"Failed at {failed_step}: {exc}",
            )
            step_stage_map = {
                "analyzing_youtube_trends": mode_order[0] if mode_order else "research",
                "research": "research",
                "script": "script",
                "voice_and_alignment": "voice",
                "storyboard": "storyboard",
                "visual_assets": vis_stage if "vis_stage" in locals() else "visuals",
                "rendering": "render",
                "metadata": "export",
            }
            target_stage = active_pipeline_stage[0] or step_stage_map.get(
                failed_step, mode_order[0] if mode_order else "research"
            )
            try:
                if target_stage in mode_order:
                    await pipeline.transition_stage(
                        project_id,
                        PipelineStageTransitionRequest(
                            stage=target_stage,
                            status="failed",
                            error_message=str(exc),
                        ),
                    )
            except Exception:
                self._artifacts.append_log(project_id, f"[Autopilot] Failed: {exc}")

    async def stop_autopilot(self, project_id: str) -> AutopilotStatusResponse:
        """Stop production now. Finished work is kept and Resume continues from the same step."""
        await self._project_repo.get_project(project_id)
        task = _AUTOPILOT_TASKS.get(project_id)
        if task is not None and not task.done():
            self._emit(project_id, detail="Stopping…", log_line="Stop requested")
            task.cancel()
            # The worker records the stop itself; give it a moment to unwind.
            await asyncio.wait({task}, timeout=15)
        else:
            await self._cancel_project_renders(project_id)
            current = self.get_status(project_id)
            if current.status in ("awaiting_review", "running", "queued"):
                self._emit(
                    project_id,
                    status="stopped",
                    detail="Stopped by you. Press Resume to continue from here.",
                    log_line="Stopped by you",
                )
        return self.get_status(project_id)

    async def _cancel_project_renders(self, project_id: str) -> None:
        """Mark this project's queued/running render jobs cancelled (and stop their tasks)."""
        from app.services.render_service import _ACTIVE_TASKS  # local: avoid import cycle

        try:
            for job in await self._render_repo.list_project_render_jobs(project_id):
                if job.get("status") not in ("queued", "running"):
                    continue
                running = _ACTIVE_TASKS.pop(job["id"], None)
                if running is not None and not running.done():
                    running.cancel()
                await self._render_repo.update_render_job(
                    job["id"],
                    {
                        "status": "cancelled",
                        "current_stage": "cancelled",
                        "error_message": "Stopped by user.",
                        "completed_at": utc_now(),
                    },
                )
        except Exception:
            logger.debug("render cancellation during stop failed", exc_info=True)

    async def _needs_storyboard_review(self, project_id: str) -> bool:
        project = await self._project_repo.get_project(project_id)
        wanted = project.get("review_storyboard")
        if wanted is None:
            wanted = self._settings.autopilot_storyboard_review
        if not wanted:
            return False
        latest = await self._sb_repo.get_latest_storyboard(project_id)
        return latest is not None and not latest[0].get("human_approved_at")

    async def review_storyboard(
        self, project_id: str, payload: StoryboardReviewRequest
    ) -> AutopilotStatusResponse:
        """Approve the paused shot plan (production continues) or revise it with feedback."""
        project = await self._project_repo.get_project(project_id)
        task = _AUTOPILOT_TASKS.get(project_id)
        if task is not None and not task.done():
            raise WorkflowPreconditionError(
                "Production is still running; review the shot plan once it pauses.",
                code="AUTOPILOT_BUSY",
            )
        latest = await self._sb_repo.get_latest_storyboard(project_id)
        if latest is None:
            raise WorkflowPreconditionError(
                "There is no shot plan to review yet.", code="STORYBOARD_MISSING"
            )
        feedback = payload.feedback.strip()
        resume = AutopilotRequest(
            youtube_trend_strategy=True,
            override_budget=True,
            run_synchronously=payload.run_synchronously,
        )
        if payload.action == "approve":
            if feedback:  # notes for the rest of production (shots, music, SEO)
                notes = [*(project.get("review_notes") or []), feedback]
                await self._project_repo.set_review_notes(project_id, notes)
            await self._sb_repo.update_storyboard(
                latest[0]["id"], {"status": "approved", "human_approved_at": utc_now()}
            )
            self._emit(project_id, log_line="Shot plan approved by you; continuing production")
            return await self.start_autopilot(project_id, resume)

        if len(feedback) < 3:
            raise WorkflowPreconditionError(
                "Tell the studio what to change (at least a few words).",
                code="FEEDBACK_REQUIRED",
            )
        label = "facts & script" if payload.scope == "facts" else "shots"
        notes = [*(project.get("review_notes") or []), f"({label}) {feedback}"]
        await self._project_repo.set_review_notes(project_id, notes)
        if payload.scope == "facts":
            # Facts live in the research and the words in the recorded voice lines: redo them.
            await self._rs_repo.delete_project_research_and_scripts(project_id)
            await self._cd_repo.delete_project_dialogues(project_id)
            await self._project_repo.set_web_knowledge(project_id, [], None)  # search again
            st = _AUTOPILOT_STATE.get(project_id)
            if st is not None:
                st.completed_steps = [
                    s for s in st.completed_steps if s not in {"research", "script", "voice_and_alignment"}
                ]
        await self._sb_repo.delete_project_storyboards(project_id)
        st = _AUTOPILOT_STATE.get(project_id)
        if st is not None:
            st.completed_steps = [s for s in st.completed_steps if s != "storyboard"]
        self._emit(
            project_id,
            log_line=f"Revising the {label} with your feedback: {feedback[:120]}",
        )
        return await self.start_autopilot(project_id, resume)

    async def regenerate_scenes_and_rerender(
        self, project_id: str, scene_indices: list[int], override_budget: bool
    ) -> None:
        """Bounded regeneration for specific flagged scenes followed by MP4 recomposition."""
        asset_service = AssetService(
            settings=self._settings,
            storage=self._storage,
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            sb_repo=self._sb_repo,
            asset_repo=self._asset_repo,
            cost_service=self._cost_service,
            image_adapter_factory=self._image_factory,
            video_adapter_factory=self._video_factory,
            ffmpeg_engine=self._ffmpeg_engine,
            cd_repo=self._cd_repo,
        )
        remotion_runner = self._remotion_runner or SubprocessRemotionRunner(self._settings)
        remotion_service = RemotionService(
            settings=self._settings,
            storage=self._storage,
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            sb_repo=self._sb_repo,
            cd_repo=self._cd_repo,
            asset_repo=self._asset_repo,
            executor=self._executor,
            artifacts=self._artifacts,
            remotion_runner=remotion_runner,
        )
        blender_runner = self._blender_runner or SubprocessBlenderRunner(self._settings)
        blender_service = Blender3DService(
            settings=self._settings,
            storage=self._storage,
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            sb_repo=self._sb_repo,
            cd_repo=self._cd_repo,
            asset_repo=self._asset_repo,
            blender_runner=blender_runner,
            image_adapter_factory=self._image_factory,
            artifacts=self._artifacts,
        )
        render_service = RenderService(
            settings=self._settings,
            storage=self._storage,
            project_repo=self._project_repo,
            rs_repo=self._rs_repo,
            sb_repo=self._sb_repo,
            cd_repo=self._cd_repo,
            asset_repo=self._asset_repo,
            render_repo=self._render_repo,
            ffmpeg_engine=self._ffmpeg_engine,
        )
        scenes = await self._sb_repo.list_scenes(project_id)
        if not scenes:
            return
        has_remotion = remotion_runner.find_executable() is not None
        has_blender = blender_runner.find_executable() is not None
        target_set = set(scene_indices)
        for idx, sc in enumerate(scenes, start=1):
            if idx not in target_set:
                continue
            vtype = str(sc.get("visual_type") or "ai_image")
            if vtype in _REMOTION_VISUAL_TYPES and has_remotion:
                await remotion_service.generate_scene_remotion(
                    sc["id"], RemotionRenderRequest(preview_only=False, force_refresh=True)
                )
            elif vtype == "blender_3d" and has_blender:
                await blender_service.render_scene_3d(
                    sc["id"], Render3DSceneRequest(force_refresh=True)
                )
            else:
                await asset_service.generate_scene_visual(
                    sc["id"],
                    GenerateVisualRequest(override_budget=override_budget, force_regenerate=True),
                )
        await render_service.start_render(
            project_id,
            RenderRequest(
                quality=RenderQualityPreset.HIGH,
                enable_transitions=True,
                duck_background_music=True,
                normalize_audio=True,
                run_synchronously=True,
            ),
        )
