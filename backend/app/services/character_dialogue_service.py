"""Phase 3 Multi-Character Storytelling and Multi-Voice Synthesis services."""

from __future__ import annotations

import base64
import logging
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.exceptions import (
    BudgetExceededError,
    NotFoundError,
    ProviderConfigurationError,
    ProviderExecutionError,
    StudioError,
    WorkflowPreconditionError,
)
from app.core.storage import StorageService, sanitize_filename
from app.providers.executor import ProviderExecutor
from app.providers.voice.base import VoiceSettings
from app.providers.voice.factory import build_voice_adapter
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.character_dialogue import (
    AIDialogueConversionOutput,
    BatchAudioGenerationResponse,
    BatchAudioResultItem,
    CharacterCreate,
    CharacterListResponse,
    CharacterResponse,
    CharacterUpdate,
    DialogueCreate,
    DialogueListResponse,
    DialogueReorderRequest,
    DialogueResponse,
    DialoguesFromScriptRequest,
    DialogueUpdate,
    GenderPresentation,
    VoiceListResponse,
    VoicePreviewRequest,
    VoicePreviewResponse,
    VoiceProfileResponse,
)
from app.schemas.common import ProductionStage, TaskType
from app.services.project_service import CostService

logger = logging.getLogger(__name__)


def _audio_url(project_id: str, audio_file_path: str | None) -> str | None:
    if not audio_file_path:
        return None
    filename = Path(audio_file_path).name
    return f"/api/v1/audio/files/{project_id}/{filename}"


_DEFAULT_VOICE_MODELS: dict[str, str] = {
    "elevenlabs": "eleven_multilingual_v2",
    "openai_tts": "tts-1",
    "google_tts": "wavenet",
    "mock": "mock-voice-v1",
}


class CharacterDialogueService:
    """Manages reusable characters, speaker dialogues, and per-dialogue voice synthesis."""

    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        project_repo: ProjectRepository,
        rs_repo: ResearchScriptRepository,
        cd_repo: CharacterDialogueRepository,
        cost_service: CostService,
        executor: ProviderExecutor,
        voice_adapter_factory: Any = None,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._cd_repo = cd_repo
        self._cost_service = cost_service
        self._executor = executor
        self._voice_adapter_factory = voice_adapter_factory

    def _get_voice_adapter(self, provider: str):
        if self._voice_adapter_factory is not None:
            return self._voice_adapter_factory(provider)
        return build_voice_adapter(self._settings, provider)

    def _resolve_voice_model(self, provider: str, explicit_model: str | None) -> str:
        """Pick an explicit model, matching configured default, or provider-safe default."""
        if explicit_model and explicit_model.strip():
            return explicit_model.strip()
        norm = provider.strip().lower()
        if (
            norm == (self._settings.voice_provider or "").strip().lower()
            and self._settings.voice_model
        ):
            return self._settings.voice_model.strip()
        if norm == "openai_tts" and self._settings.openai_tts_model:
            return self._settings.openai_tts_model.strip()
        return _DEFAULT_VOICE_MODELS.get(norm, "")

    def _to_dialogue_response(self, doc: dict[str, Any]) -> DialogueResponse:
        return DialogueResponse(
            **doc,
            audio_url=_audio_url(doc["project_id"], doc.get("audio_file_path")),
        )

    # --- Characters ---

    async def create_project_character(
        self, project_id: str, payload: CharacterCreate
    ) -> CharacterResponse:
        await self._project_repo.get_project(project_id)
        doc = await self._cd_repo.create_character(
            project_id=project_id, fields=payload.model_dump(mode="json")
        )
        return CharacterResponse(**doc)

    async def create_reusable_character(self, payload: CharacterCreate) -> CharacterResponse:
        doc = await self._cd_repo.create_character(
            project_id=None, fields=payload.model_dump(mode="json")
        )
        return CharacterResponse(**doc)

    async def list_project_characters(self, project_id: str) -> CharacterListResponse:
        await self._project_repo.get_project(project_id)
        docs = await self._cd_repo.list_project_characters(project_id)
        items = [CharacterResponse(**d) for d in docs]
        return CharacterListResponse(items=items, total=len(items))

    async def list_reusable_characters(self) -> CharacterListResponse:
        docs = await self._cd_repo.list_reusable_characters()
        items = [CharacterResponse(**d) for d in docs]
        return CharacterListResponse(items=items, total=len(items))

    async def import_character_to_project(
        self, project_id: str, character_id: str
    ) -> CharacterResponse:
        await self._project_repo.get_project(project_id)
        source = await self._cd_repo.get_character(character_id)
        fields = {
            k: v
            for k, v in source.items()
            if k not in {"id", "project_id", "created_at", "updated_at"}
        }
        fields["is_reusable"] = False  # cloned instance belongs to target project
        cloned = await self._cd_repo.create_character(project_id=project_id, fields=fields)
        return CharacterResponse(**cloned)

    async def update_character(
        self, character_id: str, payload: CharacterUpdate
    ) -> CharacterResponse:
        updates = payload.model_dump(exclude_unset=True, mode="json")
        if not updates:
            return CharacterResponse(**await self._cd_repo.get_character(character_id))
        updated = await self._cd_repo.update_character(character_id, updates)
        return CharacterResponse(**updated)

    async def delete_character(self, character_id: str) -> None:
        await self._cd_repo.delete_character(character_id)

    # --- Voices ---

    async def list_voices(
        self, provider: str | None = None, language: str | None = None
    ) -> VoiceListResponse:
        resolved = (provider or self._settings.voice_provider or "mock").strip().lower()
        adapter = self._get_voice_adapter(resolved)
        voices = await adapter.list_voices(language=language)
        key_ok = True if resolved == "mock" else bool(self._settings.get_provider_api_key(resolved))
        return VoiceListResponse(
            provider=resolved,
            api_key_configured=key_ok,
            voices=[
                VoiceProfileResponse(
                    voice_id=v.voice_id,
                    name=v.name,
                    provider=v.provider,
                    gender=v.gender,
                    languages=list(v.languages),
                    supports_emotion=v.supports_emotion,
                    supports_speed=v.supports_speed,
                    supports_pitch=v.supports_pitch,
                    sample_description=v.sample_description,
                )
                for v in voices
            ],
        )

    async def preview_voice(self, payload: VoicePreviewRequest) -> VoicePreviewResponse:
        adapter = self._get_voice_adapter(payload.provider)
        vs = VoiceSettings(**payload.voice_settings.model_dump())
        model = self._resolve_voice_model(payload.provider, payload.model)
        logger.info(
            "[Voice] Previewing provider=%s voice_id=%s model=%s...",
            payload.provider,
            payload.voice_id,
            model,
        )
        result = await adapter.synthesize(
            text=payload.text,
            voice_id=payload.voice_id,
            language=payload.language,
            emotion=payload.emotion,
            settings=vs,
            model=model,
            timeout_seconds=self._settings.request_timeout_seconds,
        )
        return VoicePreviewResponse(
            provider=result.provider,
            voice_id=result.voice_id,
            mime_type=result.mime_type,
            duration_seconds=result.duration_seconds,
            audio_base64=base64.b64encode(result.audio_bytes).decode("ascii"),
            warnings=result.warnings,
        )

    # --- Dialogues ---

    async def _ensure_project_cast(
        self, project: dict[str, Any], auto_seed: bool
    ) -> list[dict[str, Any]]:
        chars = await self._cd_repo.list_project_characters(project["id"])
        if chars:
            return chars
        if not auto_seed:
            raise WorkflowPreconditionError(
                "No characters exist in this project yet.",
                code="NO_CHARACTERS",
                recovery_hint="Create at least one character or enable auto_create_default_cast.",
            )

        default_provider = self._settings.voice_provider or "mock"
        is_mock = default_provider == "mock"
        starter_cast = [
            CharacterCreate(
                speaker_key="narrator",
                name="Narrator",
                role="Male narrator",
                description="Primary storytelling narrator",
                gender_presentation=GenderPresentation.MALE,
                language=project["language"],
                voice_provider=default_provider,
                voice_id="mock_narrator_male" if is_mock else "JBFqnCBsd6RMkjVDRZzb",
                is_reusable=False,
            ),
            CharacterCreate(
                speaker_key="scientist_female",
                name="Dr. Meera",
                role="Female scientist",
                description="Astrophysicist asking sharp, curious questions",
                gender_presentation=GenderPresentation.FEMALE,
                language=project["language"],
                voice_provider=default_provider,
                voice_id="mock_scientist_female" if is_mock else "EXAVITQu4vr4xnSDxMaL",
                is_reusable=False,
            ),
            CharacterCreate(
                speaker_key="scientist_male",
                name="Dr. Kabir",
                role="Male scientist",
                description="Explains complex concepts simply",
                gender_presentation=GenderPresentation.MALE,
                language=project["language"],
                voice_provider=default_provider,
                voice_id="mock_scientist_male" if is_mock else "pNInz6obpgDQGcFmaJgB",
                is_reusable=False,
            ),
        ]
        created: list[dict[str, Any]] = []
        for c in starter_cast:
            created.append(
                await self._cd_repo.create_character(
                    project_id=project["id"], fields=c.model_dump(mode="json")
                )
            )
        return created

    async def convert_script_to_dialogues(
        self, project_id: str, payload: DialoguesFromScriptRequest
    ) -> DialogueListResponse:
        project = await self._project_repo.get_project(project_id)
        script = await self._rs_repo.get_latest_script(project_id)
        if script is None:
            raise WorkflowPreconditionError(
                "Generate a script before converting into multi-speaker dialogues.",
                code="SCRIPT_MISSING",
                recovery_hint="Generate and review the project script in Phase 2 first.",
            )

        summary = await self._cost_service.get_global_summary()
        if (
            summary.cost_tracking_enabled
            and summary.budget_exceeded
            and summary.require_approval_before_expensive_generation
            and not payload.override_budget
        ):
            raise BudgetExceededError(summary.current_month_actual_usd, summary.monthly_budget_usd)

        chars = await self._ensure_project_cast(project, payload.auto_create_default_cast)
        by_key = {c["speaker_key"]: c for c in chars}
        fallback_char = chars[0]

        roster_desc = "\n".join(
            f"- speaker_key='{c['speaker_key']}', name='{c['name']}', role='{c['role']}'"
            for c in chars
        )
        sections_desc = "\n\n".join(
            f"[section_id={s['section_id']}] {s['title']}\n{s['narration_text']}"
            for s in script["sections"]
        )

        system_prompt = (
            "Convert the script sections into structured multi-speaker dialogues using ONLY "
            "the provided speaker_key values. Keep language natural and consistent."
        )
        user_prompt = (
            f"Language: {project['language']}\n"
            f"Available Characters:\n{roster_desc}\n\n"
            f"Script Sections:\n{sections_desc}"
        )

        result = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=AIDialogueConversionOutput,
        )
        parsed = result.parsed_json or {}

        entries: list[dict[str, Any]] = []
        for idx, item in enumerate(parsed.get("dialogues") or []):
            speaker_char = by_key.get(item.get("speaker_key"), fallback_char)
            text = (item.get("text") or "").strip()
            if not text:
                continue
            entries.append(
                {
                    "script_id": script["id"],
                    "section_id": item.get("section_id") or script["sections"][0]["section_id"],
                    "order_index": idx,
                    "speaker_id": speaker_char["id"],
                    "speaker_name": speaker_char["name"],
                    "speaker_key": speaker_char["speaker_key"],
                    "text": text,
                    "emotion": item.get("emotion") or "neutral",
                    "pause_after_ms": int(item.get("pause_after_ms") or 350),
                    "delivery_notes": "",
                    "voice_id": speaker_char.get("voice_id"),
                    "voice_provider": speaker_char.get("voice_provider"),
                    "voice_model": speaker_char.get("voice_model"),
                    "audio_file_path": None,
                    "duration_seconds": None,
                    "audio_status": "pending",
                    "last_error": None,
                    "cost_usd": 0.0,
                }
            )

        saved = await self._cd_repo.replace_project_dialogues(project_id, entries)
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=result.provider,
            model=result.model,
            task_type=TaskType.STRUCTURE.value,
            input_units=result.input_units,
            output_units=result.output_units,
            estimated_cost_usd=result.estimated_cost_usd,
            new_stage=ProductionStage.CHARACTERS.value,
        )
        return DialogueListResponse(
            items=[self._to_dialogue_response(d) for d in saved],
            total=len(saved),
        )

    async def list_dialogues(self, project_id: str) -> DialogueListResponse:
        await self._project_repo.get_project(project_id)
        docs = await self._cd_repo.list_dialogues(project_id)
        return DialogueListResponse(
            items=[self._to_dialogue_response(d) for d in docs],
            total=len(docs),
        )

    async def create_dialogue(self, project_id: str, payload: DialogueCreate) -> DialogueResponse:
        await self._project_repo.get_project(project_id)
        char = await self._resolve_speaker(project_id, payload.speaker_id)
        existing = await self._cd_repo.list_dialogues(project_id)
        next_order = (max((d["order_index"] for d in existing), default=-1)) + 1

        doc = await self._cd_repo.create_dialogue(
            project_id=project_id,
            fields={
                "script_id": None,
                "section_id": payload.section_id,
                "order_index": next_order,
                "speaker_id": char["id"],
                "speaker_name": char["name"],
                "speaker_key": char["speaker_key"],
                "text": payload.text,
                "emotion": payload.emotion,
                "pause_after_ms": payload.pause_after_ms,
                "delivery_notes": payload.delivery_notes,
                "voice_id": char.get("voice_id"),
                "voice_provider": char.get("voice_provider"),
                "voice_model": char.get("voice_model"),
                "audio_file_path": None,
                "duration_seconds": None,
                "audio_status": "pending",
                "last_error": None,
                "cost_usd": 0.0,
            },
        )
        return self._to_dialogue_response(doc)

    async def _resolve_speaker(self, project_id: str, speaker_id_or_key: str) -> dict[str, Any]:
        chars = await self._cd_repo.list_project_characters(project_id)
        for c in chars:
            if c["id"] == speaker_id_or_key or c["speaker_key"] == speaker_id_or_key:
                return c
        raise NotFoundError("Character", speaker_id_or_key)

    async def update_dialogue(self, dialogue_id: str, payload: DialogueUpdate) -> DialogueResponse:
        current = await self._cd_repo.get_dialogue(dialogue_id)
        updates = payload.model_dump(exclude_unset=True, mode="json")
        if not updates:
            return self._to_dialogue_response(current)

        if "speaker_id" in updates:
            char = await self._resolve_speaker(current["project_id"], updates["speaker_id"])
            updates["speaker_id"] = char["id"]
            updates["speaker_name"] = char["name"]
            updates["speaker_key"] = char["speaker_key"]
            updates["voice_id"] = char.get("voice_id")
            updates["voice_provider"] = char.get("voice_provider")
            updates["voice_model"] = char.get("voice_model")
            updates["audio_status"] = "pending"

        if "text" in updates and updates["text"] != current["text"]:
            updates["audio_status"] = "pending"

        updated = await self._cd_repo.update_dialogue(dialogue_id, updates)
        return self._to_dialogue_response(updated)

    async def reorder_dialogues(
        self, project_id: str, payload: DialogueReorderRequest
    ) -> DialogueListResponse:
        await self._project_repo.get_project(project_id)
        existing = await self._cd_repo.list_dialogues(project_id)
        existing_ids = {d["id"] for d in existing}
        if set(payload.dialogue_ids) != existing_ids or len(payload.dialogue_ids) != len(existing):
            raise StudioError(
                "Reorder list must contain every dialogue ID for this project exactly once.",
                code="INVALID_DIALOGUE_ORDER",
                status_code=422,
            )

        for idx, did in enumerate(payload.dialogue_ids):
            await self._cd_repo.update_dialogue(did, {"order_index": idx})
        return await self.list_dialogues(project_id)

    async def delete_dialogue(self, dialogue_id: str) -> None:
        await self._cd_repo.delete_dialogue(dialogue_id)

    # --- Audio Generation ---

    async def generate_dialogue_audio(self, dialogue_id: str) -> DialogueResponse:
        dialogue = await self._cd_repo.get_dialogue(dialogue_id)
        project = await self._project_repo.get_project(dialogue["project_id"])

        text = (dialogue.get("text") or "").strip()
        if not text:
            raise StudioError(
                "Cannot generate audio for an empty dialogue.",
                code="EMPTY_DIALOGUE",
                status_code=422,
            )

        # Resolve latest character voice assignment
        char = await self._cd_repo.get_character(dialogue["speaker_id"])
        voice_id = (char.get("voice_id") or "").strip()
        voice_provider = (char.get("voice_provider") or "").strip().lower()
        voice_model = self._resolve_voice_model(voice_provider, char.get("voice_model"))

        if not voice_id or not voice_provider:
            err_msg = f"Character '{char['name']}' is missing a voice assignment."
            await self._cd_repo.update_dialogue(
                dialogue_id, {"audio_status": "failed", "last_error": err_msg}
            )
            raise ProviderConfigurationError(
                err_msg,
                code="MISSING_VOICE_ASSIGNMENT",
                recovery_hint="Assign a voice provider and voice ID to the character first.",
            )

        adapter = self._get_voice_adapter(voice_provider)
        logger.info(
            "[Voice] Synthesizing dialogue=%s speaker='%s' via %s/%s...",
            dialogue_id[:8],
            char["name"],
            voice_provider,
            voice_id,
        )
        if len(text) > adapter.max_text_length:
            err_msg = (
                f"Dialogue length ({len(text)} chars) exceeds {voice_provider} "
                f"limit ({adapter.max_text_length} chars)."
            )
            await self._cd_repo.update_dialogue(
                dialogue_id, {"audio_status": "failed", "last_error": err_msg}
            )
            raise StudioError(
                err_msg,
                code="DIALOGUE_TOO_LONG",
                status_code=422,
                recovery_hint="Split the long dialogue into two shorter entries.",
            )

        if project["language"] not in adapter.supported_languages:
            err_msg = (
                f"Voice provider '{voice_provider}' does not support language "
                f"'{project['language']}'."
            )
            await self._cd_repo.update_dialogue(
                dialogue_id, {"audio_status": "failed", "last_error": err_msg}
            )
            raise ProviderExecutionError(
                err_msg,
                code="UNSUPPORTED_LANGUAGE",
                status_code=422,
            )

        vs = VoiceSettings(**(char.get("voice_settings") or {}))
        try:
            synth = await adapter.synthesize(
                text=text,
                voice_id=voice_id,
                language=project["language"],
                emotion=dialogue.get("emotion") or "neutral",
                settings=vs,
                model=voice_model,
                timeout_seconds=self._settings.request_timeout_seconds,
            )
        except StudioError as exc:
            await self._cd_repo.update_dialogue(
                dialogue_id, {"audio_status": "failed", "last_error": exc.message}
            )
            raise

        self._storage.ensure_project_dir(project["id"])
        safe_filename = sanitize_filename(f"{dialogue_id}.{synth.file_extension}")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project["id"]), "audio", safe_filename
        )
        out_path.write_bytes(synth.audio_bytes)
        rel_path = str(out_path.relative_to(self._storage.root.parent))

        updated = await self._cd_repo.update_dialogue(
            dialogue_id,
            {
                "voice_id": synth.voice_id,
                "voice_provider": synth.provider,
                "voice_model": synth.model,
                "audio_file_path": rel_path,
                "duration_seconds": synth.duration_seconds,
                "audio_status": "completed",
                "last_error": None,
                "cost_usd": synth.estimated_cost_usd,
            },
        )
        await self._rs_repo.record_cost_and_stage(
            project_id=project["id"],
            provider=synth.provider,
            model=synth.model,
            task_type=TaskType.VOICE.value,
            input_units=synth.characters_billed,
            output_units=0,
            estimated_cost_usd=synth.estimated_cost_usd,
        )
        return self._to_dialogue_response(updated)

    async def generate_all_project_audio(
        self, project_id: str, only_pending: bool = True
    ) -> BatchAudioGenerationResponse:
        await self._project_repo.get_project(project_id)
        dialogues = await self._cd_repo.list_dialogues(project_id)

        results: list[BatchAudioResultItem] = []
        succeeded = 0
        failed = 0

        for d in dialogues:
            if only_pending and d.get("audio_status") == "completed" and d.get("audio_file_path"):
                continue
            try:
                done = await self.generate_dialogue_audio(d["id"])
                succeeded += 1
                results.append(
                    BatchAudioResultItem(
                        dialogue_id=d["id"],
                        status="completed",
                        audio_url=done.audio_url,
                        duration_seconds=done.duration_seconds,
                    )
                )
            except StudioError as exc:
                failed += 1
                results.append(
                    BatchAudioResultItem(
                        dialogue_id=d["id"],
                        status="failed",
                        error=exc.message,
                    )
                )

        return BatchAudioGenerationResponse(
            project_id=project_id,
            succeeded=succeeded,
            failed=failed,
            results=results,
        )
