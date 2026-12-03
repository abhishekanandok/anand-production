"""Autonomous YouTube-trending end-to-end video production orchestrator."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.config import Settings
from app.core.artifacts import ProjectArtifactStore
from app.core.storage import StorageService
from app.providers.blender.runner import SubprocessBlenderRunner
from app.providers.executor import ProviderExecutor
from app.providers.ffmpeg.renderer import SubprocessFFmpegEngine
from app.providers.remotion.runner import SubprocessRemotionRunner
from app.repositories.asset_repo import AssetRepository
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.metadata_repo import MetadataRepository
from app.repositories.render_repo import RenderRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.asset import AnimateImageRequest, GenerateVisualRequest
from app.schemas.autopilot import (
    AIYouTubeTrendPlan,
    AutopilotRequest,
    AutopilotStatusResponse,
)
from app.schemas.blender_3d import Render3DSceneRequest
from app.schemas.character_dialogue import DialoguesFromScriptRequest, VoiceAlignRequest
from app.schemas.common import ProductionMode, TaskType
from app.schemas.metadata import MetadataGenerateRequest, MetadataUpdateRequest
from app.schemas.pipeline import PipelineStageTransitionRequest
from app.schemas.remotion import RemotionRenderRequest
from app.schemas.render import RenderQualityPreset, RenderRequest
from app.schemas.research import ResearchGenerateRequest
from app.schemas.script import ScriptGenerateRequest
from app.schemas.storyboard import StoryboardGenerateRequest
from app.services.asset_service import AssetService
from app.services.blender_3d_service import Blender3DService
from app.services.character_dialogue_service import CharacterDialogueService
from app.services.metadata_service import MetadataService
from app.services.pipeline_service import PipelineService
from app.services.project_service import CostService
from app.services.remotion_service import RemotionService
from app.services.render_service import RenderService
from app.services.research_script_service import ResearchScriptService
from app.services.storyboard_service import StoryboardService

logger = logging.getLogger(__name__)

_AUTOPILOT_TASKS: dict[str, asyncio.Task[None]] = {}
_AUTOPILOT_STATE: dict[str, AutopilotStatusResponse] = {}

_REMOTION_VISUAL_TYPES = {
    "remotion_motion_graphics",
    "infographic",
    "map_animation",
    "timeline_animation",
    "data_visualization",
    "ui_demo",
}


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
        ffmpeg_engine: Any = None,
        blender_runner: Any = None,
        remotion_runner: Any = None,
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
        self._artifacts = artifacts or ProjectArtifactStore(storage)
        self._cost_service = CostService(project_repo, settings)
        self._image_factory = image_adapter_factory
        self._video_factory = video_adapter_factory
        self._voice_factory = voice_adapter_factory
        self._transcription_factory = transcription_adapter_factory
        self._ffmpeg_engine = ffmpeg_engine
        self._blender_runner = blender_runner
        self._remotion_runner = remotion_runner

    def get_status(self, project_id: str) -> AutopilotStatusResponse:
        if project_id in _AUTOPILOT_STATE:
            return _AUTOPILOT_STATE[project_id]
        return AutopilotStatusResponse(
            project_id=project_id,
            status="idle",
            current_step="ready",
            completed_steps=[],
        )

    async def start_autopilot(
        self, project_id: str, payload: AutopilotRequest
    ) -> AutopilotStatusResponse:
        project = await self._project_repo.get_project(project_id)
        if not project.get("autonomous_mode"):
            await self._project_repo.update_project(project_id, {"autonomous_mode": True})

        existing_task = _AUTOPILOT_TASKS.get(project_id)
        if existing_task and not existing_task.done():
            return self.get_status(project_id)

        state = AutopilotStatusResponse(
            project_id=project_id,
            status="running",
            current_step="analyzing_youtube_trends",
            completed_steps=[],
        )
        _AUTOPILOT_STATE[project_id] = state

        if payload.run_synchronously:
            await self._execute(project_id, payload)
            return _AUTOPILOT_STATE[project_id]

        task = asyncio.create_task(self._execute(project_id, payload))
        _AUTOPILOT_TASKS[project_id] = task
        task.add_done_callback(lambda _t: _AUTOPILOT_TASKS.pop(project_id, None))
        return state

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
        state = _AUTOPILOT_STATE[project_id]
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

            # 1. Autonomous YouTube Trend Strategy
            trend_extra = ""
            if payload.youtube_trend_strategy:
                trend_plan = await self._decide_youtube_trend_strategy(project)
                state.trend_plan = trend_plan
                trend_extra = (
                    f"YouTube Trending Strategy: {trend_plan.viral_hook_angle}. "
                    f"Pacing: {trend_plan.pacing_tempo}. "
                    f"Visual Direction: {trend_plan.visual_direction}."
                )
                self._artifacts.append_log(project_id, f"[Autopilot] {trend_extra}")
                state.completed_steps.append("youtube_trend_strategy")

            # 2. Research + Script (auto-approved unless audio_to_video)
            if mode != ProductionMode.AUDIO_TO_VIDEO.value:
                state.current_step = "research"
                if await self._rs_repo.get_latest_research(project_id) is None:
                    await rs_service.generate_research(
                        project_id,
                        ResearchGenerateRequest(
                            focus_instructions=trend_extra or None,
                            override_budget=payload.override_budget,
                        ),
                    )
                await rs_service.approve_research(project_id)
                state.completed_steps.append("research")

                state.current_step = "script"
                if await self._rs_repo.get_latest_script(project_id) is None:
                    await rs_service.generate_script(
                        project_id,
                        ScriptGenerateRequest(
                            additional_instructions=trend_extra[:950] if trend_extra else None,
                            override_budget=payload.override_budget,
                        ),
                    )
                await rs_service.approve_script(project_id)
                state.completed_steps.append("script")

                # 3. Cast Dialogues & Voice + Word Alignment
                state.current_step = "voice_and_alignment"
                dlgs = await self._cd_repo.list_dialogues(project_id)
                if not dlgs:
                    dlgs_res = await cd_service.convert_script_to_dialogues(
                        project_id, DialoguesFromScriptRequest()
                    )
                    dlgs = [d.model_dump() for d in dlgs_res.items]

                if dlgs:
                    batch = await cd_service.generate_all_project_audio(
                        project_id, only_pending=True
                    )
                    if batch.failed > 0:
                        state.warnings.append(
                            f"Voice synthesis partially skipped ({batch.failed} failed)."
                        )
                    elif batch.succeeded > 0:
                        await cd_service.align_project_audio(
                            project_id, VoiceAlignRequest(override_budget=payload.override_budget)
                        )
                state.completed_steps.append("voice_and_alignment")

            # 4. Storyboard Planning & Auto-Approve
            state.current_step = "storyboard"
            existing_sb = await self._sb_repo.get_latest_storyboard(project_id)
            if existing_sb is None:
                sb_resp = await sb_service.generate_storyboard(
                    project_id,
                    StoryboardGenerateRequest(
                        additional_instructions=trend_extra or None,
                        override_budget=payload.override_budget,
                    ),
                )
            else:
                sb_resp = await sb_service.approve_all_scenes(project_id)
            if sb_resp.status != "approved":
                sb_resp = await sb_service.approve_all_scenes(project_id)
            state.completed_steps.append("storyboard")

            # 5. Intelligent Visual Asset Synthesis per Scene (Remotion / 3D / AI Image + Ken Burns)
            state.current_step = "visual_assets"
            has_remotion = remotion_runner.find_executable() is not None
            has_blender = blender_runner.find_executable() is not None
            ffmpeg_probe = self._ffmpeg_engine or SubprocessFFmpegEngine(self._settings)
            try:
                ffmpeg_probe.check_installed()
                has_ffmpeg = True
            except Exception:
                has_ffmpeg = False

            for sc in sb_resp.scenes:
                vtype = sc.visual_type.value
                if vtype in _REMOTION_VISUAL_TYPES and has_remotion:
                    await remotion_service.generate_scene_remotion(
                        sc.id, RemotionRenderRequest(preview_only=False)
                    )
                    continue
                if vtype == "blender_3d" and has_blender:
                    await blender_service.render_scene_3d(sc.id, Render3DSceneRequest())
                    continue

                await asset_service.generate_scene_visual(
                    sc.id,
                    GenerateVisualRequest(override_budget=payload.override_budget),
                )
                if has_ffmpeg:
                    await asset_service.animate_scene_image(
                        sc.id,
                        AnimateImageRequest(camera_movement=sc.camera_movement),
                    )
            state.completed_steps.append("visual_assets")

            # 6. Final Composition Render + QA
            state.current_step = "rendering"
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
                    run_synchronously=True,
                ),
            )
            state.completed_steps.append("rendering")
            if job.export_id:
                state.export_id = job.export_id
                state.export_url = f"/api/v1/exports/{job.export_id}/download?kind=video"

            # 7. SEO Packaging
            state.current_step = "metadata"
            await meta_service.generate_metadata(
                project_id, MetadataGenerateRequest(override_budget=payload.override_budget)
            )
            await meta_service.update_metadata(
                project_id, MetadataUpdateRequest(approval_status="approved")
            )
            state.completed_steps.append("metadata")

            await pipeline.transition_stage(
                project_id,
                PipelineStageTransitionRequest(stage="export", status="completed"),
            )
            state.status = "completed"
            state.current_step = "completed"
            self._artifacts.append_log(
                project_id,
                f"[Autopilot] Autonomous production completed cleanly (export={state.export_id}).",
            )
        except Exception as exc:
            logger.exception(
                "[Autopilot] Project %s failed at step %s", project_id, state.current_step
            )
            state.status = "failed"
            state.error_message = str(exc)
            step_stage_map = {
                "analyzing_youtube_trends": "research",
                "research": "research",
                "script": "script",
                "voice_and_alignment": "voice",
                "storyboard": "storyboard",
                "visual_assets": "visuals",
                "rendering": "render",
                "metadata": "export",
            }
            try:
                await pipeline.transition_stage(
                    project_id,
                    PipelineStageTransitionRequest(
                        stage=step_stage_map.get(state.current_step, "research"),
                        status="failed",
                        error_message=str(exc),
                    ),
                )
            except Exception:
                self._artifacts.append_log(project_id, f"[Autopilot] Failed: {exc}")
