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
from app.providers.resilience import classify_error, gemini_chain, run_with_fallback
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


def asset_url(project_id: str, output_path: str) -> str:
    return f"/api/v1/assets/files/{project_id}/{Path(output_path).name}"


def music_prompt_for(
    project: dict[str, Any], style: ProjectStyle, scenes: list[dict[str, Any]]
) -> str:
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
        (
            # Action-led formats (slapstick): the score is the lead voice and follows the gags.
            "No vocals, no lyrics. The music leads: energetic and playful with frequent "
            "dynamic changes (sneaky passages, fast chase runs, comic stings, sudden stops), "
            "and only brief, sparse dialogue to leave room for."
            if style.speech_density < 1.0
            else "No vocals, no lyrics. Leaves room for dialogue (mid-low energy, clear of "
            "1-4 kHz). Loopable, steady tempo."
        ),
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
            res, _used = await run_with_fallback(
                gemini_chain(provider, model, self._settings.image_fallback_models),
                lambda m: adapter.generate_image(
                    prompt=prompt,
                    aspect_ratio=aspect_ratio,
                    model=m,
                    timeout_seconds=self._settings.request_timeout_seconds,
                ),
                label="character sheet",
            )
            self._storage.ensure_project_dir(project["id"])
            fname = sanitize_filename(
                f"charref_{ch['id']}_{uuid.uuid4().hex[:8]}.{res.file_extension}"
            )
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

    async def make_keyframe(
        self,
        scene: dict[str, Any],
        style: ProjectStyle,
        characters: dict[str, dict[str, Any]],
        *,
        override_budget: bool,
        safe_mode: bool = False,
    ) -> Any:
        return await self._assets.generate_scene_visual(
            scene["id"],
            GenerateVisualRequest(
                prompt_override=(
                    build_safe_keyframe_prompt(scene, style, characters)
                    if safe_mode
                    else build_keyframe_prompt(scene, style, characters)
                ),
                override_budget=override_budget,
            ),
        )

    async def make_clip(
        self,
        scene: dict[str, Any],
        style: ProjectStyle,
        characters: dict[str, dict[str, Any]],
        image: Any,
        *,
        override_budget: bool,
        safe_mode: bool = False,
    ) -> Any:
        seconds = float(scene.get("duration_seconds") or 4.0)
        return await self._assets.generate_scene_video(
            scene["id"],
            GenerateVideoRequest(
                prompt_override=(
                    build_safe_motion_prompt(scene, style, characters)
                    if safe_mode
                    else build_motion_prompt(scene, style, characters)
                ),
                reference_asset_id=image.id,
                use_character_reference=False,
                duration_seconds=max(3, min(10, math.ceil(seconds + 0.6))),
                confirm_expensive=True,
                override_budget=override_budget,
            ),
        )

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
        """Keyframe + clip for one shot (used for single-shot regeneration)."""
        sid = scene["id"]
        await progress(sid, {"stage": "keyframe"})
        image = await self.make_keyframe(
            scene, style, characters, override_budget=override_budget, safe_mode=safe_mode
        )
        await progress(sid, {"stage": "animating", "image_url": image.file_url})
        clip = await self.make_clip(
            scene, style, characters, image, override_budget=override_budget, safe_mode=safe_mode
        )
        await progress(
            sid, {"stage": "ready", "image_url": image.file_url, "clip_url": clip.file_url}
        )
        return {
            "scene_id": sid,
            "image": image.id,
            "clip": clip.id,
            "project_id": scene["project_id"],
        }

    async def produce_all(
        self,
        scenes: list[dict[str, Any]],
        style: ProjectStyle,
        *,
        override_budget: bool,
        progress: SceneProgressCallback,
        concurrency: int = 8,
    ) -> list[str]:
        """Produce every shot as fast as the API allows. Returns ids of shots that failed.

        Phase 1 draws every keyframe at once (the image model allows ~100/min), phase 2
        requests every AI clip at once (per-model pacing in `resilience.py` keeps them under
        the video model's limits; retries + model fallback happen there). Code-animated
        shots run alongside. A shot whose clip cannot be made still gets camera motion on
        its keyframe, so a finished video never has holes.
        """
        if not scenes:
            return []
        project_id = scenes[0]["project_id"]
        characters = {
            str(c["speaker_key"]): c
            for c in await self._cd_repo.list_project_characters(project_id)
        }
        mg_sem = asyncio.Semaphore(3)  # Remotion renders are CPU-heavy
        image_sem = asyncio.Semaphore(12)
        clip_sem = asyncio.Semaphore(max(1, concurrency))
        total_seconds = sum(float(x.get("duration_seconds") or 0.0) for x in scenes)
        failed: list[str] = []
        self.quota_exhausted = False

        async def _motion_graphics(sc: dict[str, Any]) -> bool:
            """Code-animated shot via the Remotion scene writer. False = fall back to AI video."""
            writer = getattr(self, "_mg_writer", None)
            if writer is None or not writer.available():
                return False
            try:
                async with mg_sem:
                    await progress(sc["id"], {"stage": "animating", "engine": "motion_graphics"})
                    beats: list[int] = []
                    try:  # let motion hit the music: wait (briefly) for the beat grid
                        await asyncio.wait_for(self.music_ready.wait(), timeout=150)
                    except TimeoutError:
                        pass
                    if getattr(self, "beat_grid", None) is not None:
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
                        "model": "remotion",
                        "clip_url": asset_url(sc["project_id"], doc["output_path"]),
                    },
                )
                return True
            except Exception as exc:
                logger.warning(
                    "[Engine] Motion-graphics shot %s failed, using AI video: %s",
                    sc.get("title"),
                    exc,
                )
                return False

        async def _ai_shot(sc: dict[str, Any]) -> None:
            sid = sc["id"]
            # Phase 1: keyframe (retried with a family-safe prompt if refused).
            image = None
            last_exc: Exception | None = None
            for safe in (False, True):
                try:
                    async with image_sem:
                        await progress(sid, {"stage": "keyframe"})
                        image = await self.make_keyframe(
                            sc, style, characters, override_budget=override_budget, safe_mode=safe
                        )
                    break
                except Exception as exc:
                    last_exc = exc
                    if classify_error(exc) != "safety":
                        break
            if image is None:
                failed.append(sid)
                await progress(sid, {"stage": "failed", "error": str(last_exc)[:240]})
                return
            await progress(sid, {"stage": "animating", "image_url": image.file_url})

            # Phase 2: AI clip (resilience layer already retried and fell back across models).
            if not self.quota_exhausted:
                for safe in (False, True):
                    try:
                        async with clip_sem:
                            if self.quota_exhausted:  # tripped while this shot was queued
                                break
                            clip = await self.make_clip(
                                sc,
                                style,
                                characters,
                                image,
                                override_budget=override_budget,
                                safe_mode=safe,
                            )
                        await progress(
                            sid,
                            {
                                "stage": "ready",
                                "image_url": image.file_url,
                                "clip_url": clip.file_url,
                                "model": getattr(clip, "model", None),
                                "clip_seconds": getattr(clip, "duration_seconds", None),
                            },
                        )
                        return
                    except Exception as exc:
                        last_exc = exc
                        kind = classify_error(exc)
                        logger.warning(
                            "[Engine] Clip for %s failed (%s): %s", sc.get("title"), kind, exc
                        )
                        if kind == "rate_limit":
                            # Every video model in the chain is out of quota: stop asking.
                            self.quota_exhausted = True
                            break
                        if kind != "safety":
                            break

            # Fallback: camera motion on the keyframe we already have.
            if await self._camera_motion_fallback(sc):
                reason = (
                    "AI video quota exhausted"
                    if self.quota_exhausted
                    else f"AI video failed ({str(last_exc)[:120]})"
                )
                await progress(
                    sid,
                    {
                        "stage": "ready",
                        "fallback": True,
                        "model": "camera motion",
                        "image_url": image.file_url,
                        "error": f"{reason}; camera motion used",
                    },
                )
                return
            failed.append(sid)
            await progress(sid, {"stage": "failed", "error": str(last_exc)[:240]})

        async def _shot(sc: dict[str, Any]) -> None:
            if style.wants_motion_graphics(str(sc.get("visual_type") or "")):
                if await _motion_graphics(sc):
                    return
            await _ai_shot(sc)

        await asyncio.gather(*(_shot(sc) for sc in scenes))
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
            logger.warning(
                "[Engine] Camera-motion fallback failed for %s: %s", scene.get("title"), exc
            )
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
