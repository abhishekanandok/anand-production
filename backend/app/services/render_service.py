"""Phase 8 FFmpeg Video Rendering, Subtitles, Resume/Cancel, and QA service."""

from __future__ import annotations

import asyncio
import inspect
import logging
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.artifacts import ProjectArtifactStore
from app.core.exceptions import StudioError, WorkflowPreconditionError
from app.core.storage import StorageService, sanitize_filename
from app.providers.ffmpeg.renderer import (
    FFmpegEngineProtocol,
    RenderSceneInput,
    SubprocessFFmpegEngine,
    build_finishing_filter,
    transition_overlap,
)
from app.repositories.asset_repo import AssetRepository
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.render_repo import RenderRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.common import ProductionStage, utc_now
from app.schemas.render import (
    ExportResponse,
    ProjectRendersResponse,
    RenderJobResponse,
    RenderQualityPreset,
    RenderRequest,
    SubtitleConfig,
)
from app.schemas.storyboard import aspect_ratio_for_output_format
from app.services.captions import (
    build_caption_chunks,
    build_source_cards,
    build_title_overlays,
    render_karaoke_ass,
)
from app.services.sound_effects import ensure_sound, plan_sound_effects
from app.services.style_context import CINEMATIC_VISUAL_TYPES, load_project_style
from app.services.subtitle_service import build_subtitle_cues, render_ass, render_srt

_QUALITY_CRF = {
    RenderQualityPreset.DRAFT: 28,
    RenderQualityPreset.STANDARD: 22,
    RenderQualityPreset.HIGH: 18,
}

_ACTIVE_TASKS: dict[str, asyncio.Task[None]] = {}
logger = logging.getLogger(__name__)


def _resolution_for_project(
    output_format: str, requested: str | None, *, preview_only: bool = False
) -> tuple[int, int, str, str]:
    if requested:
        w, h = (int(x) for x in requested.split("x"))
        ar = "9:16" if h > w else ("1:1" if h == w else "16:9")
        exp_type = (
            "preview_draft"
            if preview_only
            else (
                "shorts_9_16" if ar == "9:16" else ("square_1_1" if ar == "1:1" else "youtube_16_9")
            )
        )
        return w, h, ar, exp_type

    ar = aspect_ratio_for_output_format(output_format)
    if preview_only:
        if ar == "9:16":
            return 720, 1280, "9:16", "preview_draft"
        if ar == "1:1":
            return 720, 720, "1:1", "preview_draft"
        return 1280, 720, "16:9", "preview_draft"
    if ar == "9:16":
        return 1080, 1920, "9:16", "shorts_9_16"
    if ar == "1:1":
        return 1080, 1080, "1:1", "square_1_1"
    return 1920, 1080, "16:9", "youtube_16_9"


class RenderService:
    """Orchestrates persistent FFmpeg rendering, resumability, cancellation, and QA."""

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
        self._engine: FFmpegEngineProtocol = ffmpeg_engine or SubprocessFFmpegEngine(settings)

    def _resolve_disk_path(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self._storage.root.parent / p)

    def _to_export_response(self, doc: dict[str, Any]) -> ExportResponse:
        eid = doc["id"]
        return ExportResponse(
            **doc,
            file_url=f"/api/v1/exports/{eid}/download?kind=video",
            subtitle_srt_url=(
                f"/api/v1/exports/{eid}/download?kind=srt" if doc.get("subtitle_srt_path") else None
            ),
            subtitle_ass_url=(
                f"/api/v1/exports/{eid}/download?kind=ass" if doc.get("subtitle_ass_path") else None
            ),
        )

    async def _to_job_response(self, doc: dict[str, Any]) -> RenderJobResponse:
        exp = None
        if doc.get("export_id"):
            try:
                exp_doc = await self._render_repo.get_export(doc["export_id"])
                exp = self._to_export_response(exp_doc)
            except Exception:
                exp = None
        return RenderJobResponse(**doc, export=exp)

    async def start_render(self, project_id: str, payload: RenderRequest) -> RenderJobResponse:
        project = await self._project_repo.get_project(project_id)
        self._engine.check_installed()

        if await self._render_repo.has_active_job(project_id):
            raise StudioError(
                "A render job is already pending or running for this project.",
                code="DUPLICATE_JOB",
                status_code=409,
                recovery_hint="Wait for the current render job to finish or cancel it first.",
            )

        scenes = await self._sb_repo.list_scenes(project_id)
        if not scenes:
            raise WorkflowPreconditionError(
                "Create storyboard scenes before rendering a video.",
                code="STORYBOARD_MISSING",
                recovery_hint="Generate storyboard scenes first.",
            )
        unapproved = [
            s["title"] for s in scenes if s.get("approval_status", "pending") != "approved"
        ]
        if unapproved and not project.get("autonomous_mode"):
            raise WorkflowPreconditionError(
                f"Storyboard approval is required before rendering. Pending scenes: {', '.join(unapproved[:3])}.",
                code="STORYBOARD_NOT_APPROVED",
                recovery_hint="Review and approve all storyboard scenes in the Storyboard tab before rendering.",
            )

        w, h, ar, exp_type = _resolution_for_project(
            project["output_format"],
            payload.resolution,
            preview_only=payload.preview_only,
        )
        effective_quality = RenderQualityPreset.DRAFT if payload.preview_only else payload.quality
        job_doc = await self._render_repo.create_render_job(
            {
                "project_id": project_id,
                "job_type": f"render_{exp_type}",
                "status": "pending",
                "progress": 0,
                "current_stage": "queued",
                "resolution": f"{w}x{h}",
                "aspect_ratio": ar,
                "fps": payload.fps,
                "quality": effective_quality.value,
                "export_type": exp_type,
                "render_options": payload.model_dump(mode="json"),
                "intermediate_scene_paths": [],
                "logs": ["Render job queued."],
                "error_message": None,
                "export_id": None,
                "started_at": None,
                "completed_at": None,
            }
        )

        if payload.run_synchronously:
            await self._execute_render_job(job_doc["id"])
            updated = await self._render_repo.get_render_job(job_doc["id"])
            return await self._to_job_response(updated)

        task = asyncio.create_task(self._execute_render_job(job_doc["id"]))
        _ACTIVE_TASKS[job_doc["id"]] = task
        task.add_done_callback(lambda _t: _ACTIVE_TASKS.pop(job_doc["id"], None))
        return await self._to_job_response(job_doc)

    async def resume_job(self, job_id: str, run_synchronously: bool = False) -> RenderJobResponse:
        job = await self._render_repo.get_render_job(job_id)
        if job["status"] not in {"failed", "cancelled"}:
            raise StudioError(
                f"Cannot resume job in status '{job['status']}'.",
                code="INVALID_JOB_STATE",
                status_code=409,
            )
        self._engine.check_installed()
        await self._render_repo.update_render_job(
            job_id,
            {
                "status": "pending",
                "error_message": None,
                "current_stage": "resuming",
            },
        )
        await self._render_repo.append_job_log(
            job_id, "Resuming render job from saved intermediate scenes."
        )

        if run_synchronously:
            await self._execute_render_job(job_id)
            return await self._to_job_response(await self._render_repo.get_render_job(job_id))

        task = asyncio.create_task(self._execute_render_job(job_id))
        _ACTIVE_TASKS[job_id] = task
        task.add_done_callback(lambda _t: _ACTIVE_TASKS.pop(job_id, None))
        return await self._to_job_response(await self._render_repo.get_render_job(job_id))

    async def cancel_job(self, job_id: str) -> RenderJobResponse:
        job = await self._render_repo.get_render_job(job_id)
        if job["status"] in {"completed", "cancelled"}:
            return await self._to_job_response(job)
        task = _ACTIVE_TASKS.pop(job_id, None)
        if task and not task.done():
            task.cancel()
        updated = await self._render_repo.update_render_job(
            job_id,
            {
                "status": "cancelled",
                "current_stage": "cancelled",
                "error_message": "Cancelled by user.",
                "completed_at": utc_now(),
            },
        )
        await self._render_repo.append_job_log(job_id, "Job cancelled by user.")
        return await self._to_job_response(updated)

    async def get_job(self, job_id: str) -> RenderJobResponse:
        doc = await self._render_repo.get_render_job(job_id)
        return await self._to_job_response(doc)

    async def list_project_renders(self, project_id: str) -> ProjectRendersResponse:
        await self._project_repo.get_project(project_id)
        jobs_docs = await self._render_repo.list_project_render_jobs(project_id)
        exports_docs = await self._render_repo.list_project_exports(project_id)
        jobs = [await self._to_job_response(j) for j in jobs_docs]
        exports = [self._to_export_response(e) for e in exports_docs]
        return ProjectRendersResponse(jobs=jobs, exports=exports)

    async def get_export_file(self, export_id: str, kind: str) -> tuple[Path, str, str]:
        exp = await self._render_repo.get_export(export_id)
        if kind == "srt":
            rel = exp.get("subtitle_srt_path")
            mime = "application/x-subrip"
        elif kind == "ass":
            rel = exp.get("subtitle_ass_path")
            mime = "text/plain; charset=utf-8"
        else:
            rel = exp.get("file_path")
            mime = "video/mp4"

        if not rel:
            raise StudioError(
                f"Requested export artifact '{kind}' does not exist.",
                code="NOT_FOUND",
                status_code=404,
            )
        path = self._resolve_disk_path(rel)
        if not path.exists():
            raise StudioError(
                "Export file missing on disk.", code="MISSING_EXPORT_FILE", status_code=404
            )
        return path, mime, path.name

    async def _planned_sound_effects(
        self, project_id: str, scenes: list[dict[str, Any]], job_id: str
    ) -> list[tuple[Path, float]]:
        """Synthesized SFX cues for this cut (never fails the render)."""
        try:
            ffmpeg_exe = self._engine.check_installed()[0]
            cues = plan_sound_effects(scenes)
            tracks: list[tuple[Path, float]] = []
            for cue in cues:
                path = await ensure_sound(self._storage, ffmpeg_exe, cue["sound"])
                if path is not None:
                    tracks.append((path, float(cue["at"])))
            if tracks:
                await self._render_repo.append_job_log(
                    job_id, f"Added {len(tracks)} sound effect(s) to the mix."
                )
            return tracks
        except Exception as exc:
            logger.warning("[Render] Sound effects skipped for %s: %s", project_id, exc)
            return []

    async def _is_cancelled(self, job_id: str) -> bool:
        cur = await self._render_repo.get_render_job(job_id)
        return cur.get("status") == "cancelled"

    async def _execute_render_job(self, job_id: str) -> None:
        job = await self._render_repo.get_render_job(job_id)
        project_id = job["project_id"]
        opts = job.get("render_options") or {}
        sub_cfg = SubtitleConfig(**(opts.get("subtitle_config") or {}))
        w, h = (int(x) for x in job["resolution"].split("x"))
        fps = int(job["fps"])
        crf = _QUALITY_CRF[RenderQualityPreset(job["quality"])]
        logger.info(
            "[Render][job=%s] Starting video render for project=%s (%sx%s @ %sfps, quality=%s).",
            job_id[:8],
            project_id,
            w,
            h,
            fps,
            job["quality"],
        )

        try:
            await self._render_repo.update_render_job(
                job_id,
                {
                    "status": "running",
                    "started_at": utc_now(),
                    "current_stage": "preparing_subtitles",
                    "progress": 10,
                },
            )
            self._storage.ensure_project_dir(project_id)
            self._storage.ensure_base_dirs()
            renders_dir = self._storage.resolve_within_root(
                "projects", sanitize_filename(project_id), "renders"
            )

            # 1. Subtitles
            dialogues = await self._cd_repo.list_dialogues(project_id)
            srt_path: Path | None = None
            ass_path: Path | None = None
            active_sub_path: Path | None = None
            # Subtitle files are always written as sidecars (handy for YouTube captions);
            # they are only burned into the picture when explicitly enabled.
            if dialogues:
                cues = build_subtitle_cues(dialogues)
                srt_path = renders_dir / f"{job_id}.srt"
                srt_path.write_text(
                    render_srt(cues, show_speaker_labels=sub_cfg.show_speaker_labels),
                    encoding="utf-8",
                )
                ass_path = renders_dir / f"{job_id}.ass"
                ass_path.write_text(
                    (
                        # Word-by-word captions from our own voice alignment.
                        render_karaoke_ass(
                            build_caption_chunks(dialogues, max_words=sub_cfg.max_words),
                            sub_cfg,
                            w,
                            h,
                        )
                        if sub_cfg.style == "karaoke"
                        else render_ass(cues, sub_cfg, w, h)
                    ),
                    encoding="utf-8",
                )
                if sub_cfg.enabled and sub_cfg.style != "karaoke":
                    active_sub_path = ass_path if sub_cfg.format.value == "ass" else srt_path
                logger.info(
                    "[Render][job=%s] Step 1/4: Generated %d subtitle cues (SRT + ASS).",
                    job_id[:8],
                    len(cues),
                )
                await self._render_repo.append_job_log(
                    job_id, f"Generated {len(cues)} subtitle cues (SRT + ASS)."
                )

            # 1b. What gets burned in: word-highlight captions (if enabled) + every shot's exact
            # on-screen text, drawn by us (AI image/video models misspell text and numbers).
            scenes = await self._sb_repo.list_scenes(project_id)
            titles = build_title_overlays(scenes) if sub_cfg.on_screen_text else []
            sources = build_source_cards(scenes) if sub_cfg.on_screen_text else []
            burn_captions = bool(dialogues) and sub_cfg.enabled and sub_cfg.style == "karaoke"
            if burn_captions or titles or sources:
                burn_path = renders_dir / f"{job_id}_burn.ass"
                burn_path.write_text(
                    render_karaoke_ass(
                        build_caption_chunks(dialogues, max_words=sub_cfg.max_words)
                        if burn_captions
                        else [],
                        sub_cfg,
                        w,
                        h,
                        titles=titles,
                        sources=sources,
                    ),
                    encoding="utf-8",
                )
                active_sub_path = burn_path
                if titles:
                    await self._render_repo.append_job_log(
                        job_id, f"Burning {len(titles)} on-screen text title(s) exactly as written."
                    )

            # 2. Scene intermediate renders (resumable: skip existing non-empty segments!)
            assets = await self._asset_repo.list_project_assets(project_id)
            assets_by_scene: dict[str, dict[str, Any]] = {}
            for a in assets:
                sid = a.get("scene_id")
                if sid and sid not in assets_by_scene:
                    assets_by_scene[sid] = a

            # Cinematic finishing (grade/vignette/grain) follows the project's style skill.
            project_doc = await self._project_repo.get_project(project_id)
            style = await load_project_style(self._project_repo._db, project_doc)
            if not self._settings.cinematic_finishing_enabled or style.is_animated:
                # Cartoon/animated looks keep their clean colours: no grain, vignette or grade.
                cinematic_finish = ""
            else:
                cinematic_finish = build_finishing_filter(
                    grade_preset=style.grade_preset,
                    grain_strength=int(self._settings.film_grain_strength),
                )

            # Transitions overlap neighbouring shots; lengthen each shot by its overlap so the
            # picture stays locked to the voice track instead of drifting ahead of it.
            enable_transitions = bool(opts.get("enable_transitions", True))
            scene_transitions = [
                (sc.get("transition") or "crossfade") if enable_transitions else "cut"
                for sc in scenes
            ]
            base_durations = [float(sc.get("duration_seconds") or 6) for sc in scenes]
            overlaps = [
                transition_overlap(scene_transitions[i], base_durations[i], base_durations[i + 1])
                for i in range(len(scenes) - 1)
            ]
            render_durations = [
                d + (overlaps[i] if i < len(overlaps) else 0.0)
                for i, d in enumerate(base_durations)
            ]

            segment_paths: list[Path] = []
            saved_rels = list(job.get("intermediate_scene_paths") or [])
            total_scenes = max(1, len(scenes))

            for idx, sc in enumerate(scenes):
                if await self._is_cancelled(job_id):
                    return
                seg_path = renders_dir / f"{job_id}_scene_{idx:03d}.mp4"
                seg_rel = str(seg_path.relative_to(self._storage.root.parent))

                if seg_path.exists() and seg_path.stat().st_size > 0 and seg_rel in saved_rels:
                    segment_paths.append(seg_path)
                    logger.info(
                        "[Render][job=%s] Step 2/4: Reusing cached scene segment %d/%d (%s).",
                        job_id[:8],
                        idx + 1,
                        total_scenes,
                        sc.get("title", sc["id"]),
                    )
                    await self._render_repo.append_job_log(
                        job_id, f"Reused completed intermediate scene {idx + 1}/{total_scenes}."
                    )
                    continue

                matched_asset = assets_by_scene.get(sc["id"])
                if matched_asset is None:
                    # Never cut to a blank frame: borrow the nearest neighbouring shot's media
                    # (e.g. when the AI refused both the keyframe and the clip for this shot).
                    for offset in (-1, 1, -2, 2, -3, 3):
                        j = idx + offset
                        if 0 <= j < len(scenes) and scenes[j]["id"] in assets_by_scene:
                            matched_asset = assets_by_scene[scenes[j]["id"]]
                            await self._render_repo.append_job_log(
                                job_id,
                                f"Scene {idx + 1} had no visual; reused scene {j + 1}'s media.",
                            )
                            break
                vis_path = (
                    self._resolve_disk_path(matched_asset["output_path"]) if matched_asset else None
                )
                is_vid = bool(
                    matched_asset and matched_asset.get("mime_type", "").startswith("video/")
                )
                logger.info(
                    "[Render][job=%s] Step 2/4: Rendering scene %d/%d '%s' (%ss, video=%s)...",
                    job_id[:8],
                    idx + 1,
                    total_scenes,
                    sc.get("title", sc["id"]),
                    sc["duration_seconds"],
                    is_vid,
                )
                await self._engine.render_scene_segment(
                    scene=RenderSceneInput(
                        scene_id=sc["id"],
                        order_index=idx,
                        duration_seconds=render_durations[idx],
                        visual_path=vis_path,
                        is_video=is_vid,
                        camera_movement=sc.get("camera_movement") or "Slow push-in",
                        finishing=(
                            cinematic_finish
                            if str(sc.get("visual_type") or "ai_image") in CINEMATIC_VISUAL_TYPES
                            else ""
                        ),
                    ),
                    output_path=seg_path,
                    width=w,
                    height=h,
                    fps=fps,
                    crf=crf,
                )
                segment_paths.append(seg_path)
                if seg_rel not in saved_rels:
                    saved_rels.append(seg_rel)
                pct = 15 + int(((idx + 1) / total_scenes) * 45)
                await self._render_repo.update_render_job(
                    job_id,
                    {
                        "intermediate_scene_paths": saved_rels,
                        "current_stage": "rendering_scenes",
                        "progress": pct,
                    },
                )

            if await self._is_cancelled(job_id):
                return

            # 3. Compose audio + video + subtitles
            logger.info(
                "[Render][job=%s] Step 3/4: Composing %d scene(s), %d audio clip(s), subtitles=%s...",
                job_id[:8],
                len(segment_paths),
                len([d for d in dialogues if d.get("audio_file_path")]),
                bool(active_sub_path),
            )
            await self._render_repo.append_job_log(
                job_id,
                "Composing scenes, multi-speaker audio, and subtitles.",
                progress=70,
                stage="composing",
            )
            dialogue_audio: list[tuple[Path, float]] = []
            for d in dialogues:
                if d.get("audio_file_path"):
                    dialogue_audio.append(
                        (
                            self._resolve_disk_path(d["audio_file_path"]),
                            float(d.get("pause_after_ms") or 350) / 1000.0,
                        )
                    )

            is_preview = (
                bool(opts.get("preview_only")) or job["quality"] == RenderQualityPreset.DRAFT.value
            )
            sub_folder = "preview" if is_preview else "final"
            export_filename = sanitize_filename(
                f"{project_id}_{job_id[:8]}{'_preview' if is_preview else ''}.mp4"
            )
            final_mp4 = self._storage.resolve_within_root("exports", export_filename)
            project_render_copy = self._storage.resolve_within_root(
                "projects", sanitize_filename(project_id), "renders", sub_folder, export_filename
            )
            project_render_copy.parent.mkdir(parents=True, exist_ok=True)

            # Auto-discover background music & SFX tracks if present
            bgm_path: Path | None = None
            bgm_asset_id = opts.get("background_music_asset_id")
            if bgm_asset_id:
                try:
                    bgm_doc = await self._asset_repo.get_asset(bgm_asset_id)
                    cand = self._resolve_disk_path(bgm_doc["output_path"])
                    if cand.exists():
                        bgm_path = cand
                except Exception:
                    bgm_path = None
            if bgm_path is None:
                audio_asset = next(
                    (
                        a
                        for a in assets
                        if a.get("asset_type") == "audio"
                        and self._resolve_disk_path(a["output_path"]).exists()
                    ),
                    None,
                )
                if audio_asset:
                    bgm_path = self._resolve_disk_path(audio_asset["output_path"])
                else:
                    music_dir = self._storage.resolve_within_root(
                        "projects", sanitize_filename(project_id), "assets", "music"
                    )
                    if music_dir.exists():
                        first_bgm = next(
                            (
                                p
                                for p in sorted(music_dir.iterdir())
                                if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg"}
                            ),
                            None,
                        )
                        if first_bgm:
                            bgm_path = first_bgm

            music_offset = 0.0
            if bgm_path is not None:
                bgm_doc = next(
                    (
                        a
                        for a in assets
                        if a.get("beat_grid")
                        and self._resolve_disk_path(a["output_path"]) == bgm_path
                    ),
                    None,
                )
                if bgm_doc:
                    music_offset = float(bgm_doc["beat_grid"].get("offset") or 0.0)

            sfx_tracks: list[tuple[Path, float]] = []
            sfx_dir = self._storage.resolve_within_root(
                "projects", sanitize_filename(project_id), "assets", "sfx"
            )
            if sfx_dir.exists():
                cursor_t = 0.0
                for sc in scenes:
                    for sfx_name in sc.get("sound_effects") or []:
                        for ext in (".mp3", ".wav", ".m4a"):
                            cand = sfx_dir / f"{sanitize_filename(str(sfx_name))}{ext}"
                            if cand.exists():
                                sfx_tracks.append((cand, cursor_t))
                                break
                    cursor_t += float(sc.get("duration_seconds") or 6)

            if opts.get("sound_effects", True):
                sfx_tracks.extend(await self._planned_sound_effects(project_id, scenes, job_id))

            compose_kwargs: dict[str, Any] = {
                "scene_segments": segment_paths,
                "dialogue_audio_paths": dialogue_audio,
                "subtitle_path": active_sub_path,
                "output_path": final_mp4,
                "width": w,
                "height": h,
                "fps": fps,
                "crf": crf,
                "normalize_audio": bool(opts.get("normalize_audio", True)),
                "fade_audio_seconds": float(opts.get("fade_audio_seconds", 0.8)),
            }
            sig_params = inspect.signature(self._engine.compose_final_video).parameters
            has_varkw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig_params.values())
            optional_compose = {
                "scene_transitions": scene_transitions,
                "scene_durations": render_durations,
                "transition_overlaps": overlaps,
                "music_offset": music_offset,
                "background_music_path": bgm_path,
                "duck_background_music": bool(opts.get("duck_background_music", True)),
                "sfx_tracks": sfx_tracks,
            }
            for k, v in optional_compose.items():
                if has_varkw or k in sig_params:
                    compose_kwargs[k] = v

            await self._engine.compose_final_video(**compose_kwargs)
            if final_mp4.exists() and final_mp4.stat().st_size > 0:
                project_render_copy.write_bytes(final_mp4.read_bytes())

            if await self._is_cancelled(job_id):
                return

            # 4. Automated Quality Checks
            logger.info(
                "[Render][job=%s] Step 4/4: Running automated QA checks on %s...",
                job_id[:8],
                final_mp4.name,
            )
            await self._render_repo.append_job_log(
                job_id,
                "Running automated video & audio QA checks.",
                progress=90,
                stage="quality_checks",
            )
            expected_min_dur = float(sum(int(s.get("duration_seconds") or 0) for s in scenes))
            qa_passed, actual_dur, qa_checks = await self._engine.run_qa_checks(
                output_path=final_mp4,
                expected_width=w,
                expected_height=h,
                expected_aspect_ratio=job["aspect_ratio"],
                min_duration_seconds=expected_min_dur,
                scene_segments=segment_paths,
                subtitle_path=active_sub_path,
            )

            rel_mp4 = str(final_mp4.relative_to(self._storage.root.parent))
            rel_srt = str(srt_path.relative_to(self._storage.root.parent)) if srt_path else None
            rel_ass = str(ass_path.relative_to(self._storage.root.parent)) if ass_path else None

            export_doc = await self._render_repo.create_export(
                {
                    "project_id": project_id,
                    "render_job_id": job_id,
                    "export_type": job.get("export_type", "youtube_16_9"),
                    "file_path": rel_mp4,
                    "subtitle_srt_path": rel_srt,
                    "subtitle_ass_path": rel_ass,
                    "resolution": job["resolution"],
                    "aspect_ratio": job["aspect_ratio"],
                    "duration_seconds": actual_dur,
                    "file_size_bytes": final_mp4.stat().st_size if final_mp4.exists() else 0,
                    "is_preview": is_preview,
                    "qa_passed": qa_passed,
                    "qa_checks": [c.model_dump(mode="json") for c in qa_checks],
                }
            )

            if not qa_passed:
                failed_names = [c.name for c in qa_checks if not c.passed]
                logger.warning(
                    "[Render][job=%s] QA checks failed: %s",
                    job_id[:8],
                    ", ".join(failed_names),
                )
                await self._render_repo.update_render_job(
                    job_id,
                    {
                        "status": "failed",
                        "current_stage": "quality_checks",
                        "progress": 95,
                        "export_id": export_doc["id"],
                        "error_message": f"Automated QA checks failed: {', '.join(failed_names)}",
                        "completed_at": utc_now(),
                    },
                )
                return

            await self._render_repo.update_render_job(
                job_id,
                {
                    "status": "completed",
                    "current_stage": "completed",
                    "progress": 100,
                    "export_id": export_doc["id"],
                    "completed_at": utc_now(),
                },
            )
            await self._render_repo.append_job_log(
                job_id, "Render completed and passed all QA checks."
            )
            logger.info(
                "[Render][job=%s] Completed! Export ready at %s (duration=%.1fs).",
                job_id[:8],
                rel_mp4,
                actual_dur,
            )
            await self._rs_repo.update_project_stage(project_id, ProductionStage.SHORTS.value)
            ProjectArtifactStore(self._storage).append_log(
                project_id,
                f"Exported {'draft preview' if is_preview else 'final'} render {export_filename} ({actual_dur:.1f}s, qa_passed={qa_passed}).",
            )

        except asyncio.CancelledError:
            logger.warning("[Render][job=%s] Cancelled while rendering.", job_id[:8])
            await self._render_repo.update_render_job(
                job_id,
                {
                    "status": "cancelled",
                    "current_stage": "cancelled",
                    "error_message": "Cancelled while rendering.",
                    "completed_at": utc_now(),
                },
            )
        except Exception as exc:
            logger.error("[Render][job=%s] Render failed: %s", job_id[:8], exc)
            await self._render_repo.update_render_job(
                job_id,
                {
                    "status": "failed",
                    "error_message": str(exc),
                    "completed_at": utc_now(),
                },
            )
            await self._render_repo.append_job_log(job_id, f"Render failed: {exc}")
