"""Editor-facing post-production data: caption chunks and the sound-effects plan.

Both are derived from the same sources the render uses (voice-track word alignment and the
voice-locked shot list), so what the editor shows is what gets burned in and mixed.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.exceptions import NotFoundError, StudioError
from app.core.storage import StorageService
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.services.captions import build_caption_chunks, caption_payload
from app.services.sound_effects import LIBRARY, ensure_sound, plan_sound_effects


class PostProductionService:
    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        project_repo: ProjectRepository,
        cd_repo: CharacterDialogueRepository,
        sb_repo: StoryboardRepository,
        ffmpeg_engine: Any = None,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._project_repo = project_repo
        self._cd_repo = cd_repo
        self._sb_repo = sb_repo
        self._engine = ffmpeg_engine

    async def captions(self, project_id: str, max_words: int = 3) -> dict[str, Any]:
        await self._project_repo.get_project(project_id)
        dialogues = await self._cd_repo.list_dialogues(project_id)
        chunks = build_caption_chunks(dialogues, max_words=max_words)
        return {
            "project_id": project_id,
            "burned_in_by_default": self._settings.autopilot_burn_captions,
            "chunks": caption_payload(chunks),
        }

    async def sound_effects(self, project_id: str) -> dict[str, Any]:
        await self._project_repo.get_project(project_id)
        scenes = await self._sb_repo.list_scenes(project_id)
        return {
            "project_id": project_id,
            "enabled_by_default": self._settings.autopilot_sound_effects,
            "cues": plan_sound_effects(scenes),
            "library": [
                {"sound": r.name, "label": r.label, "duration": r.seconds}
                for r in LIBRARY.values()
            ],
        }

    async def sound_file(self, name: str) -> Path:
        if name not in LIBRARY:
            raise NotFoundError("SoundEffect", name)
        exe = None
        if self._engine is not None:
            try:
                exe = self._engine.check_installed()[0]
            except Exception:
                exe = None
        exe = exe or shutil.which(self._settings.ffmpeg_executable or "ffmpeg")
        if not exe:
            raise StudioError(
                "FFmpeg is required to synthesize sound effects.",
                code="FFMPEG_MISSING",
                status_code=503,
            )
        path = await ensure_sound(self._storage, exe, name)
        if path is None:
            raise StudioError(f"Could not synthesize '{name}'.", code="SFX_FAILED", status_code=502)
        return path
