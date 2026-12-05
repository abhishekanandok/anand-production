"""AI-video production engine: character sheets -> per-shot keyframe -> animated clip, + music.

Every shot becomes a real animated clip (Gemini Omni image-to-video) instead of a still with a
zoom. Shots are produced in parallel and report progress per scene so the editor UI can show
each one appear live.
"""

from __future__ import annotations

import asyncio
import logging
import math
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.storage import StorageService, sanitize_filename
from app.providers.image.adapters import build_image_adapter
from app.repositories.asset_repo import AssetRepository
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.schemas.asset import AnimateImageRequest, GenerateVideoRequest, GenerateVisualRequest
from app.schemas.common import ApprovalStatus, AssetType
from app.services.asset_service import AssetService
from app.services.motion_prompt import (
    build_keyframe_prompt,
    build_motion_prompt,
    build_safe_keyframe_prompt,
    build_safe_motion_prompt,
)
from app.services.music_analysis import BeatGrid, analyze_beats, choose_offset
from app.services.style_context import ProjectStyle

logger = logging.getLogger(__name__)

SceneProgressCallback = Callable[[str, dict[str, Any]], Awaitable[None]]

_MAX_SHOT_ATTEMPTS = 4
# Consecutive rate-limit failures on one shot that mean "quota exhausted", not a blip.
_QUOTA_TRIP_AFTER = 3
_RATE_LIMIT_BACKOFF_SECONDS = 20.0


def asset_url(project_id: str, output_path: str) -> str:
    return f"/api/v1/assets/files/{project_id}/{Path(output_path).name}"


def music_prompt_for(project: dict[str, Any], style: ProjectStyle, scenes: list[dict[str, Any]]) -> str:
    mood = next((s.get("background_music") for s in scenes if s.get("background_music")), "")
    style_audio = "; ".join(
        x for s in style.skills for x in (s.get("audio_design_principles") or [])[:2]
    )
    parts = [
        f"Instrumental background score for a video about: {project['topic']}.",
        f"Tone: {project.get('tone', '')}.",
        f"Mood: {mood}." if mood else "",
        f"Style reference: {style_audio}." if style_audio else "",
        f"Visual medium: {style.animation_medium}." if style.animation_medium else "",
        "No vocals, no lyrics. Leaves room for dialogue (mid-low energy, clear of 1-4 kHz). "
        "Loopable, steady tempo.",
    ]
    return " ".join(p for p in parts if p)[:900]


class ProductionEngine:
    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        asset_service: AssetService,
        asset_repo: AssetRepository,
        cd_repo: CharacterDialogueRepository,
        image_adapter_factory: Any = None,
        music_adapter_factory: Any = None,
        motion_graphics_writer: Any = None,
    ) -> None:
        self._mg_writer = motion_graphics_writer
        self.beat_grid: BeatGrid | None = None
        self.music_ready = asyncio.Event()
        self._settings = settings
        self._storage = storage
        self._assets = asset_service
        self._asset_repo = asset_repo
        self._cd_repo = cd_repo
        self._image_factory = image_adapter_factory
        self._music_factory = music_adapter_factory

    # --- characters ------------------------------------------------------------------

    async def ensure_character_sheets(
        self, project: dict[str, Any], style: ProjectStyle, aspect_ratio: str
    ) -> list[dict[str, Any]]:
        """Design every on-camera character once, in the video's medium, for consistency."""
        chars = await self._cd_repo.list_project_characters(project["id"])
        todo = [c for c in chars if c.get("on_camera", True) and not c.get("visual_reference")]

        async def _one(ch: dict[str, Any]) -> None:
            look = ch.get("consistency_instructions") or ch.get("description") or ch["role"]
            prompt = (
                f"Character design sheet for an original character named {ch['name']} "
                f"({ch['role']}, {ch.get('age_range', 'adult')}). Appearance: {look}. "
                f"{('Medium: ' + style.animation_medium + '. ') if style.animation_medium else ''}"
                f"{style.character_design + '. ' if style.character_design else ''}"
                "Full body, friendly neutral pose, plain soft background, clear face, "
                "no text or labels."
                f"{style.image_style_suffix()}"
            )
            provider = self._settings.image_provider or "mock"
            model = self._settings.image_model or "mock-image-v1"
            adapter = (
                self._image_factory(provider)
                if self._image_factory is not None
                else build_image_adapter(self._settings, provider)
            )
            res = await adapter.generate_image(
                prompt=prompt,
                aspect_ratio=aspect_ratio,
                model=model,
                timeout_seconds=self._settings.request_timeout_seconds,
            )
            self._storage.ensure_project_dir(project["id"])
            fname = sanitize_filename(f"charref_{ch['id']}_{uuid.uuid4().hex[:8]}.{res.file_extension}")
            out = self._storage.resolve_within_root(
                "projects", sanitize_filename(project["id"]), "assets", fname
            )
            out.write_bytes(res.image_bytes)
            rel = str(out.relative_to(self._storage.root.parent))
            await self._asset_repo.create_asset(
                {
                    "project_id": project["id"],
                    "scene_id": None,
                    "asset_type": AssetType.CHARACTER_REFERENCE.value,
                    "provider": res.provider,
                    "model": res.model,
                    "prompt": prompt,
                    "reference_asset_ids": [],
                    "cache_key": None,
                    "output_path": rel,
                    "mime_type": res.mime_type,
                    "width": res.width,
                    "height": res.height,
                    "duration_seconds": None,
                    "status": "completed",
                    "approval_status": ApprovalStatus.APPROVED.value,
                    "cost_usd": res.estimated_cost_usd,
                    "is_reusable": False,
                }
            )
            await self._cd_repo.update_character(
                ch["id"], {"visual_reference": asset_url(project["id"], rel)}
            )

        results = await asyncio.gather(*(_one(c) for c in todo), return_exceptions=True)
        for ch, r in zip(todo, results, strict=True):
            if isinstance(r, Exception):
                logger.warning("[Engine] Character sheet for %s failed: %s", ch["name"], r)
        return await self._cd_repo.list_project_characters(project["id"])

    # --- shots -----------------------------------------------------------------------

    async def produce_scene(
        self,
        scene: dict[str, Any],
        style: ProjectStyle,
        characters: dict[str, dict[str, Any]],
        *,
        override_budget: bool,
        progress: SceneProgressCallback,
        safe_mode: bool = False,
    ) -> dict[str, Any]:
        sid = scene["id"]
        project_id = scene["project_id"]
        await progress(sid, {"stage": "keyframe"})
        image = await self._assets.generate_scene_visual(
            sid,
            GenerateVisualRequest(
                prompt_override=(
                    build_safe_keyframe_prompt(scene, style, characters)
                    if safe_mode
                    else build_keyframe_prompt(scene, style, characters)
                ),
                override_budget=override_budget,
            ),
        )
        await progress(sid, {"stage": "animating", "image_url": image.file_url})
        seconds = float(scene.get("duration_seconds") or 4.0)
        clip = await self._assets.generate_scene_video(
            sid,
            GenerateVideoRequest(
                prompt_override=(
                    build_safe_motion_prompt(scene, style, characters)
                    if safe_mode
                    else build_motion_prompt(scene, style, characters)
                ),
                reference_asset_id=image.id,
                use_character_reference=False,
                duration_seconds=max(2, min(10, math.ceil(seconds + 0.6))),
                confirm_expensive=True,
                override_budget=override_budget,
            ),
        )
        await progress(
            sid,
            {"stage": "ready", "image_url": image.file_url, "clip_url": clip.file_url},
        )
        logger.info("[Engine] Scene %s ready (%s)", scene.get("title"), clip.file_url)
        return {"scene_id": sid, "image": image.id, "clip": clip.id, "project_id": project_id}

    async def produce_all(
        self,
        scenes: list[dict[str, Any]],
        style: ProjectStyle,
        *,
        override_budget: bool,
        progress: SceneProgressCallback,
        concurrency: int = 4,
    ) -> list[str]:
        """Produce every shot in parallel. Returns ids of scenes that failed (others are kept)."""
        if not scenes:
            return []
        project_id = scenes[0]["project_id"]
        characters = {
            str(c["speaker_key"]): c for c in await self._cd_repo.list_project_characters(project_id)
        }
        sem = asyncio.Semaphore(max(1, concurrency))
        mg_sem = asyncio.Semaphore(2)  # Remotion renders are CPU-heavy
        total_seconds = sum(float(x.get("duration_seconds") or 0.0) for x in scenes)
        failed: list[str] = []
        # Circuit breaker: once the video model's quota is confirmed exhausted, stop calling
        # it and give the remaining shots camera motion on their keyframes instead.
        breaker = {"quota_exhausted": False}
        self.quota_exhausted = False

        async def _motion_graphics(sc: dict[str, Any]) -> bool:
            """Code-animated shot via the Remotion scene writer. False = fall back to AI video."""
            writer = getattr(self, "_mg_writer", None)
            if writer is None or not writer.available():
                return False
            try:
                await progress(sc["id"], {"stage": "animating", "engine": "motion_graphics"})
                beats: list[int] = []
                try:  # let motion hit the music: wait (briefly) for the beat grid
                    await asyncio.wait_for(self.music_ready.wait(), timeout=150)
                except TimeoutError:
                    pass
                if self.beat_grid is not None:
                    beats = self.beat_grid.shot_beat_frames(
                        float(sc.get("start_seconds") or 0.0),
                        float(sc.get("duration_seconds") or 4.0),
                        30,
                        total_seconds,
                    )
                doc = await writer.produce(
                    sc, style, project_id=sc["project_id"], beat_frames=beats
                )
                await progress(
                    sc["id"],
                    {
                        "stage": "ready",
                        "engine": "motion_graphics",
                        "clip_url": asset_url(sc["project_id"], doc["output_path"]),
                    },
                )
                return True
            except Exception as exc:
                logger.warning(
                    "[Engine] Motion-graphics shot %s failed, using AI video: %s", sc.get("title"), exc
                )
                return False

        async def _guarded(sc: dict[str, Any]) -> None:
            if style.wants_motion_graphics(str(sc.get("visual_type") or "")):
                async with mg_sem:
                    if await _motion_graphics(sc):
                        return
            async with sem:
                last_exc: Exception | None = None
                safe_mode = False
                rate_limit_hits = 0
                for attempt in range(_MAX_SHOT_ATTEMPTS):
                    if breaker["quota_exhausted"]:
                        break
                    try:
                        await self.produce_scene(
                            sc,
                            style,
                            characters,
                            override_budget=override_budget,
                            progress=progress,
                            safe_mode=safe_mode,
                        )
                        return
                    except Exception as exc:
                        last_exc = exc
                        msg = str(exc).lower()
                        rate_limited = any(
                            k in msg
                            for k in ("rate-limited", "rate limit", "resource_exhausted", "429", "busy")
                        )
                        logger.warning(
                            "[Engine] Scene %s attempt %d failed (%s): %s",
                            sc.get("title"),
                            attempt + 1,
                            "rate limit" if rate_limited else "error",
                            exc,
                        )
                        if attempt + 1 >= _MAX_SHOT_ATTEMPTS:
                            break
                        if rate_limited:
                            rate_limit_hits += 1
                            if rate_limit_hits >= _QUOTA_TRIP_AFTER:
                                breaker["quota_exhausted"] = True
                                self.quota_exhausted = True
                                break
                            # Quota/throughput limit: wait and try the same prompt again.
                            await progress(sc["id"], {"stage": "queued", "error": "waiting: rate limit"})
                            await asyncio.sleep(_RATE_LIMIT_BACKOFF_SECONDS * (2**attempt))
                        else:
                            # A safety refusal repeats with the same prompt; go family-safe.
                            safe_mode = safe_mode or any(
                                k in msg for k in ("prohibited", "blocked", "safety")
                            )
                if await self._camera_motion_fallback(sc):
                    reason = (
                        "AI video quota exhausted"
                        if breaker["quota_exhausted"]
                        else f"AI video failed ({str(last_exc)[:120]})"
                    )
                    await progress(
                        sc["id"],
                        {"stage": "ready", "fallback": True, "error": f"{reason}; camera motion used"},
                    )
                    return
                failed.append(sc["id"])
                await progress(sc["id"], {"stage": "failed", "error": str(last_exc)[:240]})

        await asyncio.gather(*(_guarded(sc) for sc in scenes))
        return failed

    async def _camera_motion_fallback(self, scene: dict[str, Any]) -> bool:
        """Animate the shot's keyframe with eased camera motion (no AI video call)."""
        try:
            await self._assets.animate_scene_image(
                scene["id"],
                AnimateImageRequest(camera_movement=scene.get("camera_movement") or "push_in"),
            )
            return True
        except Exception as exc:
            logger.warning("[Engine] Camera-motion fallback failed for %s: %s", scene.get("title"), exc)
            return False

    # --- music -----------------------------------------------------------------------

    async def generate_music(
        self, project: dict[str, Any], style: ProjectStyle, scenes: list[dict[str, Any]]
    ) -> str | None:
        try:
            prompt = music_prompt_for(project, style, scenes)
            asset = await self._assets.generate_project_music(
                project["id"], prompt, music_adapter_factory=self._music_factory
            )
            path = self._storage.root.parent / asset.output_path
            grid = await asyncio.to_thread(analyze_beats, path)
            if grid is not None:
                cuts = [float(sc.get("start_seconds") or 0.0) for sc in scenes]
                grid = choose_offset(grid, cuts)
                self.beat_grid = grid
                await self._asset_repo.update_asset(asset.id, {"beat_grid": grid.to_dict()})
                logger.info(
                    "[Engine] Score %.0f BPM; music offset %.2fs puts %d%% of cuts on a beat",
                    grid.tempo_bpm,
                    grid.offset,
                    round(grid.alignment * 100),
                )
            return asset.file_url
        finally:
            self.music_ready.set()
