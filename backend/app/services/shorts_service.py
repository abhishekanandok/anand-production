"""Phase 9 Shorts highlight extraction and 9:16 vertical rendering service."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.exceptions import BudgetExceededError, WorkflowPreconditionError
from app.core.storage import StorageService, sanitize_filename
from app.providers.executor import ProviderExecutor
from app.providers.ffmpeg.renderer import (
    FFmpegEngineProtocol,
    RenderSceneInput,
    SubprocessFFmpegEngine,
)
from app.repositories.asset_repo import AssetRepository
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.render_repo import RenderRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.shorts_repo import ShortsRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.common import ProductionStage, TaskType
from app.schemas.render import SubtitleConfig, SubtitleFormat
from app.schemas.shorts import (
    AIShortsExtractionOutput,
    ShortClipListResponse,
    ShortClipResponse,
    ShortsGenerateRequest,
    ShortUpdateRequest,
)
from app.services.project_service import CostService
from app.services.subtitle_service import build_subtitle_cues, render_ass, render_srt

logger = logging.getLogger(__name__)


class ShortsService:
    """Extracts high-retention segments and renders native 9:16 vertical Shorts/Reels."""

    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        project_repo: ProjectRepository,
        rs_repo: ResearchScriptRepository,
        sb_repo: StoryboardRepository,
        cd_repo: CharacterDialogueRepository,
        asset_repo: AssetRepository,
        render_repo: RenderRepository,
        shorts_repo: ShortsRepository,
        cost_service: CostService,
        executor: ProviderExecutor,
        ffmpeg_engine: FFmpegEngineProtocol | None = None,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._sb_repo = sb_repo
        self._cd_repo = cd_repo
        self._asset_repo = asset_repo
        self._render_repo = render_repo
        self._shorts_repo = shorts_repo
        self._cost_service = cost_service
        self._executor = executor
        self._engine: FFmpegEngineProtocol = ffmpeg_engine or SubprocessFFmpegEngine(settings)

    def _resolve_disk_path(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self._storage.root.parent / p)

    def _to_response(self, doc: dict[str, Any]) -> ShortClipResponse:
        eid = doc.get("export_id")
        return ShortClipResponse(
            **doc,
            file_url=f"/api/v1/exports/{eid}/download?kind=video" if eid else None,
            subtitle_srt_url=f"/api/v1/exports/{eid}/download?kind=srt" if eid else None,
            subtitle_ass_url=f"/api/v1/exports/{eid}/download?kind=ass" if eid else None,
        )

    async def extract_shorts(
        self, project_id: str, payload: ShortsGenerateRequest
    ) -> ShortClipListResponse:
        project = await self._project_repo.get_project(project_id)
        script = await self._rs_repo.get_latest_script(project_id)
        scenes = await self._sb_repo.list_scenes(project_id)
        if script is None and not scenes:
            raise WorkflowPreconditionError(
                "Create a script or storyboard before generating Shorts.",
                code="CONTENT_MISSING",
                recovery_hint="Generate a script or storyboard first.",
            )

        summary = await self._cost_service.get_global_summary()
        if (
            summary.cost_tracking_enabled
            and summary.budget_exceeded
            and summary.require_approval_before_expensive_generation
            and not payload.override_budget
        ):
            raise BudgetExceededError(summary.current_month_actual_usd, summary.monthly_budget_usd)

        scene_lines = (
            "\n".join(
                f"- scene_id={s['id']} | title='{s['title']}' | duration={s['duration_seconds']}s"
                for s in scenes
            )
            or "No storyboard scenes yet"
        )
        script_text = script["full_text"] if script else project["topic"]

        system_prompt = (
            "You are a viral short-form video strategist for YouTube Shorts, Instagram Reels, "
            "and Facebook Reels. Extract self-contained segments with a strong hook, engaging "
            "middle, and curiosity-gap ending. Prefer vertical_rerender or smart_reframe_9_16 "
            "instead of naive center cropping."
        )
        user_prompt = (
            f"Topic: {project['topic']}\n"
            f"Language: {project['language']}\n"
            f"Platform Preset: {payload.platform_preset.value}\n"
            f"Target Short Duration: {payload.target_duration_seconds} seconds\n"
            f"Requested Count: {payload.count}\n"
            f"Scenes:\n{scene_lines}\n\n"
            f"Script:\n{script_text[:3500]}"
        )

        result = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=AIShortsExtractionOutput,
        )
        parsed = result.parsed_json or {}
        valid_scene_ids = {s["id"] for s in scenes}
        default_scene_ids = [s["id"] for s in scenes[:2]]

        entries: list[dict[str, Any]] = []
        for item in (parsed.get("shorts") or [])[: payload.count]:
            chosen_scenes = [sid for sid in (item.get("scene_ids") or []) if sid in valid_scene_ids]
            if not chosen_scenes:
                chosen_scenes = default_scene_ids
            entries.append(
                {
                    "title": item["title"],
                    "caption": item["caption"],
                    "hashtags": item.get("hashtags") or ["#shorts"],
                    "hook_text": item["hook_text"],
                    "middle_summary": item["middle_summary"],
                    "ending_curiosity_gap": item["ending_curiosity_gap"],
                    "platform_preset": payload.platform_preset.value,
                    "target_duration_seconds": payload.target_duration_seconds,
                    "source_start_seconds": float(item.get("source_start_seconds", 0.0)),
                    "source_end_seconds": float(
                        item.get("source_end_seconds", payload.target_duration_seconds)
                    ),
                    "scene_ids": chosen_scenes,
                    "reframing_strategy": item.get("reframing_strategy", "vertical_rerender"),
                    "approval_status": "pending",
                    "aspect_ratio": "9:16",
                    "resolution": "1080x1920",
                    "render_status": "draft",
                    "export_id": None,
                    "qa_passed": None,
                }
            )

        saved = await self._shorts_repo.save_shorts(project_id, entries)
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=result.provider,
            model=result.model,
            task_type=TaskType.STRUCTURE.value,
            input_units=result.input_units,
            output_units=result.output_units,
            estimated_cost_usd=result.estimated_cost_usd,
            new_stage=ProductionStage.SHORTS.value,
        )
        return ShortClipListResponse(
            items=[self._to_response(d) for d in saved],
            total=len(saved),
        )

    async def list_project_shorts(self, project_id: str) -> ShortClipListResponse:
        await self._project_repo.get_project(project_id)
        docs = await self._shorts_repo.list_project_shorts(project_id)
        return ShortClipListResponse(
            items=[self._to_response(d) for d in docs],
            total=len(docs),
        )

    async def update_short(self, short_id: str, payload: ShortUpdateRequest) -> ShortClipResponse:
        await self._shorts_repo.get_short(short_id)
        updates = payload.model_dump(exclude_unset=True, mode="json")
        if not updates:
            return self._to_response(await self._shorts_repo.get_short(short_id))
        updated = await self._shorts_repo.update_short(short_id, updates)
        return self._to_response(updated)

    async def delete_short(self, short_id: str) -> None:
        await self._shorts_repo.delete_short(short_id)

    async def render_short(self, short_id: str) -> ShortClipResponse:
        short = await self._shorts_repo.get_short(short_id)
        project_id = short["project_id"]
        logger.info(
            "[Shorts] Rendering vertical 9:16 short=%s '%s' (%ss)...",
            short_id[:8],
            short.get("title", ""),
            short.get("target_duration_seconds", 30),
        )
        self._engine.check_installed()

        all_scenes = await self._sb_repo.list_scenes(project_id)
        scene_map = {s["id"]: s for s in all_scenes}
        selected_scenes = [
            scene_map[sid] for sid in short.get("scene_ids") or [] if sid in scene_map
        ]
        if not selected_scenes:
            selected_scenes = all_scenes[:2]
        if not selected_scenes:
            raise WorkflowPreconditionError(
                "No scenes available to compose vertical short.",
                code="STORYBOARD_MISSING",
            )

        self._storage.ensure_project_dir(project_id)
        self._storage.ensure_base_dirs()
        renders_dir = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "renders"
        )

        # Build vertical 9:16 ASS + SRT captions
        dialogues = await self._cd_repo.list_dialogues(project_id)
        cues = build_subtitle_cues(
            dialogues
            or [
                {
                    "speaker_key": "narrator",
                    "speaker_name": "Narrator",
                    "text": short["hook_text"],
                    "duration_seconds": float(short["target_duration_seconds"]),
                    "pause_after_ms": 200,
                }
            ]
        )
        srt_path = renders_dir / f"short_{short_id}.srt"
        srt_path.write_text(render_srt(cues, show_speaker_labels=False), encoding="utf-8")

        sub_cfg = SubtitleConfig(
            enabled=True,
            format=SubtitleFormat.ASS,
            position="center",
            font_size=52,
            show_speaker_labels=False,
            use_speaker_colors=True,
            word_highlighting=True,
        )
        ass_path = renders_dir / f"short_{short_id}.ass"
        ass_path.write_text(render_ass(cues, sub_cfg, 1080, 1920), encoding="utf-8")

        assets = await self._asset_repo.list_project_assets(project_id)
        assets_by_scene: dict[str, dict[str, Any]] = {}
        for a in assets:
            sid = a.get("scene_id")
            if sid and sid not in assets_by_scene:
                assets_by_scene[sid] = a

        segments: list[Path] = []
        for idx, sc in enumerate(selected_scenes):
            seg_path = renders_dir / f"short_{short_id}_seg_{idx:02d}.mp4"
            matched = assets_by_scene.get(sc["id"])
            vis = self._resolve_disk_path(matched["output_path"]) if matched else None
            is_vid = bool(matched and matched.get("mime_type", "").startswith("video/"))
            await self._engine.render_scene_segment(
                scene=RenderSceneInput(
                    scene_id=sc["id"],
                    order_index=idx,
                    duration_seconds=min(
                        float(sc["duration_seconds"]),
                        float(short["target_duration_seconds"]),
                    ),
                    visual_path=vis,
                    is_video=is_vid,
                    camera_movement=sc.get("camera_movement") or "Slow push-in",
                ),
                output_path=seg_path,
                width=1080,
                height=1920,
                fps=30,
                crf=22,
            )
            segments.append(seg_path)

        dialogue_audio = [
            (
                self._resolve_disk_path(d["audio_file_path"]),
                float(d.get("pause_after_ms") or 300) / 1000.0,
            )
            for d in dialogues
            if d.get("audio_file_path")
        ]
        out_name = sanitize_filename(f"short_{project_id}_{short_id[:8]}.mp4")
        out_mp4 = self._storage.resolve_within_root("exports", out_name)

        await self._engine.compose_final_video(
            scene_segments=segments,
            dialogue_audio_paths=dialogue_audio,
            subtitle_path=ass_path,
            output_path=out_mp4,
            width=1080,
            height=1920,
            fps=30,
            crf=22,
            normalize_audio=True,
            fade_audio_seconds=0.4,
        )

        qa_passed, actual_dur, qa_checks = await self._engine.run_qa_checks(
            output_path=out_mp4,
            expected_width=1080,
            expected_height=1920,
            expected_aspect_ratio="9:16",
            min_duration_seconds=5.0,
            scene_segments=segments,
            subtitle_path=ass_path,
        )
        logger.info(
            "[Shorts] Finished vertical render %s (qa_passed=%s, duration=%.1fs).",
            out_name,
            qa_passed,
            actual_dur,
        )

        export_doc = await self._render_repo.create_export(
            {
                "project_id": project_id,
                "render_job_id": f"short-{short_id}",
                "export_type": short["platform_preset"],
                "file_path": str(out_mp4.relative_to(self._storage.root.parent)),
                "subtitle_srt_path": str(srt_path.relative_to(self._storage.root.parent)),
                "subtitle_ass_path": str(ass_path.relative_to(self._storage.root.parent)),
                "resolution": "1080x1920",
                "aspect_ratio": "9:16",
                "duration_seconds": actual_dur,
                "file_size_bytes": out_mp4.stat().st_size if out_mp4.exists() else 0,
                "qa_passed": qa_passed,
                "qa_checks": [c.model_dump(mode="json") for c in qa_checks],
            }
        )

        updated = await self._shorts_repo.update_short(
            short_id,
            {
                "render_status": "completed" if qa_passed else "failed",
                "export_id": export_doc["id"],
                "qa_passed": qa_passed,
            },
        )
        return self._to_response(updated)
