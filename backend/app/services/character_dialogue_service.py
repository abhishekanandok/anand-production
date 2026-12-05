"""Phase 3 Multi-Character Storytelling and Multi-Voice Synthesis services."""

from __future__ import annotations

import asyncio
import base64
import logging
import re
import uuid
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.artifacts import ProjectArtifactStore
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
from app.providers.resilience import gemini_chain, run_with_fallback
from app.providers.transcription.adapters import TranscriptionSegment, build_transcription_adapter
from app.providers.voice.base import VoiceSettings
from app.providers.voice.factory import build_voice_adapter
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.studio_repo import ProjectRepository
from app.repositories.voice_clone_repo import VoiceCloneRepository
from app.schemas.character_dialogue import (
    AICastPlan,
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
    VoiceAlignRequest,
    VoiceListResponse,
    VoiceManifestResponse,
    VoicePreviewRequest,
    VoicePreviewResponse,
    VoiceProfileResponse,
    VoiceSegmentManifest,
    VoiceSettingsSchema,
    WordTimingItem,
)
from app.schemas.common import ProductionStage, TaskType
from app.services.project_context import context_block
from app.services.project_service import CostService
from app.services.style_context import load_project_style
from app.services.voice_clone_service import MODEL_NAME as CLONE_MODEL
from app.services.voice_clone_service import VoiceCloneService, clone_cost, wav_duration

logger = logging.getLogger(__name__)


def _audio_url(project_id: str, audio_file_path: str | None) -> str | None:
    if not audio_file_path:
        return None
    filename = Path(audio_file_path).name
    return f"/api/v1/audio/files/{project_id}/{filename}"


_DEFAULT_VOICE_MODELS: dict[str, str] = {
    "gemini": "gemini-3.8-flash-tts",
    "google_tts": "chirp3-hd",
    "mock": "mock-voice-v1",
}

_STARTER_VOICE_IDS: dict[str, tuple[str, str, str]] = {
    "mock": ("mock_narrator_male", "mock_scientist_female", "mock_scientist_male"),
    "gemini": ("Fenrir", "Aoede", "Puck"),
    "google_tts": ("hi-IN-Chirp3-HD-Charon", "hi-IN-Chirp3-HD-Kore", "hi-IN-Chirp3-HD-Puck"),
}



# 5+ capital letters = a name written in capitals; shorter runs (TMT, LED, SUV) are acronyms.
_CAPS_WORD = re.compile(r"\b[A-Z][A-Z'&.\-]{4,}\b")
_DIGIT_RUN = re.compile(r"(?<!\d)\d{6,13}(?!\d)")


def max_plausible_seconds(spoken: str) -> float:
    """Upper bound for how long a line can take to say: a slow, dramatic read is ~1.6 words/s;
    allow that plus 2.5 s of breath. A clip longer than this contains extra speech."""
    words = len(spoken.split())
    return words / 1.6 + 2.5


def speakable_text(text: str) -> str:
    """What the voice should say for a line (the stored line itself never changes):
    brand names in capitals are read as words ("NURSHING TRADERS" -> "Nurshing Traders", not
    letter by letter) and phone-like numbers digit by digit."""
    out = _CAPS_WORD.sub(lambda m: m.group(0).capitalize(), text)
    return _DIGIT_RUN.sub(lambda m: " ".join(m.group(0)), out)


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
        artifacts: ProjectArtifactStore | None = None,
        transcription_adapter_factory: Any = None,
        voice_clone_client: Any = None,
    ) -> None:
        self._voice_clone_client = voice_clone_client
        self._settings = settings
        self._storage = storage
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._cd_repo = cd_repo
        self._cost_service = cost_service
        self._executor = executor
        self._voice_adapter_factory = voice_adapter_factory
        self._artifacts = artifacts or ProjectArtifactStore(storage)
        self._transcription_factory = transcription_adapter_factory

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
        self,
        project: dict[str, Any],
        auto_seed: bool,
        script: dict[str, Any] | None = None,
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
        if script is not None:
            try:
                cast = await self._cast_characters_with_ai(project, script)
                if cast:
                    return cast
            except Exception as exc:  # casting must never block the pipeline
                logger.warning("[Cast] AI casting failed, using starter cast: %s", exc)
        return await self._create_starter_cast(project)

    async def _cast_characters_with_ai(
        self, project: dict[str, Any], script: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Invent the cast this specific script needs and give each a fitting voice."""
        provider = (self._settings.voice_provider or "mock").strip().lower()
        adapter = self._get_voice_adapter(provider)
        voices = await adapter.list_voices(project.get("language"))
        if not voices:
            voices = await adapter.list_voices(None)
        catalog = {v.voice_id: v for v in voices}
        voice_lines = "\n".join(
            f"- {v.voice_id} | {v.gender} | {v.sample_description}" for v in voices[:80]
        )
        style = await load_project_style(self._project_repo._db, project)
        style_lines = []
        if style.animation_medium:
            style_lines.append(f"Visual medium: {style.animation_medium}")
        if style.character_design:
            style_lines.append(f"Character design language: {style.character_design}")
        if style.characters_speak_on_camera:
            style_lines.append("Characters speak on camera with lip-sync.")
        if style.casting_brief:
            style_lines.append(style.casting_brief)
        if style.faceless:
            style_lines.append(
                "FACELESS VIDEO: cast voices only (an off-screen narrator, optionally one co-host); "
                "set on_camera=false for everyone."
            )
        creator_ctx = context_block(project)
        if creator_ctx:
            style_lines.append(creator_ctx)
        creator_voice = str((project.get("creator_script") or {}).get("voice_direction") or "")
        if creator_voice:
            style_lines.append(f"The creator's voice direction (follow it): {creator_voice}")
        sections = "\n\n".join(
            f"[{s_['section_id']}] {s_['title']}\n{s_['narration_text']}"
            for s_ in script["sections"]
        )
        res = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=(
                "You are a casting director. Invent the ORIGINAL characters this specific video "
                "needs (1-5; a narrator only if the story needs one off-camera). For each give a "
                "short snake_case speaker_key, a memorable name, role, gender, age_range, "
                "personality, a precise reusable `appearance` (face, hair, body shape, outfit, "
                "colours) drawn in the requested visual medium, whether they appear on_camera, "
                "a voice_id chosen from the catalog that fits their age/gender/personality "
                "(every character a different voice), and a one-line voice_direction "
                "(pace, energy, accent). If the topic is about an animal, creature, object or "
                "body part (e.g. cats, the Moon, the heart), make that subject an expressive "
                "speaking character too, so viewers actually SEE what the video is about. "
                "Never copy existing copyrighted characters. In `appearance`, describe style, "
                "colours and outfit, never a precise child age or body details (image safety "
                "filters reject those); prefer 'young', 'teen' or non-human characters."
            ),
            user_prompt=(
                f"Topic: {project['topic']}\nLanguage: {project['language']}\n"
                f"Audience: {project.get('target_audience', '')}\nTone: {project.get('tone', '')}\n"
                + ("\n".join(style_lines) + "\n" if style_lines else "")
                + f"\nVoice catalog (voice_id | gender | character):\n{voice_lines}\n\n"
                f"Script:\n{sections}"
            ),
            response_schema=AICastPlan,
        )
        plan = (res.parsed_json or {}).get("characters") or []
        model = self._resolve_voice_model(provider, None)
        used_voices: set[str] = set()
        used_keys: set[str] = set()
        created: list[dict[str, Any]] = []
        for member in plan[:6]:
            key = re.sub(r"[^a-z0-9_]+", "_", str(member.get("speaker_key") or "").lower()).strip(
                "_"
            )
            key = key or f"character_{len(created) + 1}"
            while key in used_keys:
                key = f"{key}_2"
            used_keys.add(key)
            gender = str(member.get("gender") or "").lower()
            gender_enum = (
                GenderPresentation(gender)
                if gender in {g.value for g in GenderPresentation}
                else GenderPresentation.UNSPECIFIED
            )
            voice_id = str(member.get("voice_id") or "")
            if voice_id not in catalog or voice_id in used_voices:
                voice_id = next(
                    (
                        v.voice_id
                        for v in voices
                        if v.voice_id not in used_voices
                        and (gender_enum == GenderPresentation.UNSPECIFIED or v.gender == gender)
                    ),
                    next((v.voice_id for v in voices if v.voice_id not in used_voices), ""),
                )
            used_voices.add(voice_id)
            appearance = str(member.get("appearance") or "").strip()
            personality = str(member.get("personality") or "").strip()
            fields = CharacterCreate(
                speaker_key=key,
                name=str(member.get("name") or key.title())[:120],
                role=str(member.get("role") or "Character")[:120],
                description=(f"{personality} Appearance: {appearance}".strip())[:1000],
                gender_presentation=gender_enum,
                age_range=str(member.get("age_range") or "Adult")[:60],
                personality=personality[:500],
                language=project["language"],
                voice_provider=provider,
                voice_id=voice_id or None,
                voice_model=model or None,
                consistency_instructions=appearance[:1000],
                is_reusable=False,
            ).model_dump(mode="json")
            fields["on_camera"] = bool(member.get("on_camera", True)) and not style.faceless
            fields["voice_direction"] = str(member.get("voice_direction") or "")[:300]
            created.append(
                await self._cd_repo.create_character(project_id=project["id"], fields=fields)
            )
        logger.info(
            "[Cast] Project %s cast: %s",
            project["id"][:8],
            ", ".join(f"{c['name']} ({c['voice_id']})" for c in created),
        )
        return created

    async def _create_starter_cast(self, project: dict[str, Any]) -> list[dict[str, Any]]:

        default_provider = (self._settings.voice_provider or "mock").strip().lower()
        narrator_voice, female_voice, male_voice = _STARTER_VOICE_IDS.get(
            default_provider, _STARTER_VOICE_IDS["gemini"]
        )
        starter_cast = [
            CharacterCreate(
                speaker_key="narrator",
                name="Narrator",
                role="Male narrator",
                description="Primary storytelling narrator",
                gender_presentation=GenderPresentation.MALE,
                language=project["language"],
                voice_provider=default_provider,
                voice_id=narrator_voice,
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
                voice_id=female_voice,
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
                voice_id=male_voice,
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

    async def _creator_dialogues(
        self,
        project_id: str,
        script: dict[str, Any],
        chars: list[dict[str, Any]],
        creator: dict[str, Any],
    ) -> DialogueListResponse:
        """The creator's voice-over lines, exactly as written, one dialogue line each."""
        narrator = next(
            (c for c in chars if "narrat" in f"{c.get('speaker_key')} {c.get('role')}".lower()),
            chars[0],
        )
        entries: list[dict[str, Any]] = []
        sections = {s["section_id"] for s in script["sections"]}
        for i, scene in enumerate(creator["scenes"], start=1):
            section_id = f"creator_{i}"
            if section_id not in sections:
                continue
            lines = scene.get("voiceover_lines") or []
            for j, text in enumerate(lines):
                entries.append(
                    {
                        "script_id": script["id"],
                        "section_id": section_id,
                        "order_index": len(entries),
                        "speaker_id": narrator["id"],
                        "speaker_name": narrator["name"],
                        "speaker_key": narrator["speaker_key"],
                        "text": text,
                        "emotion": "confident",
                        # a breath between lines, a beat between scenes
                        "pause_after_ms": 350 if j < len(lines) - 1 else 600,
                        "delivery_notes": str(creator.get("voice_direction") or "")[:300],
                        "voice_id": narrator.get("voice_id"),
                        "voice_provider": narrator.get("voice_provider"),
                        "voice_model": narrator.get("voice_model"),
                        "audio_file_path": None,
                        "duration_seconds": None,
                        "audio_status": "pending",
                        "last_error": None,
                        "cost_usd": 0.0,
                    }
                )
        await self._cd_repo.replace_project_dialogues(project_id, entries)
        return await self.list_dialogues(project_id)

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

        chars = await self._ensure_project_cast(
            project, payload.auto_create_default_cast, script=script
        )
        by_key = {c["speaker_key"]: c for c in chars}
        fallback_char = chars[0]

        roster_desc = "\n".join(
            f"- speaker_key='{c['speaker_key']}', name='{c['name']}', role='{c['role']}', "
            f"personality='{c.get('personality', '')}', on_camera={c.get('on_camera', True)}"
            for c in chars
        )
        sections_desc = "\n\n".join(
            f"[section_id={s['section_id']}] {s['title']}\n{s['narration_text']}"
            for s in script["sections"]
        )

        creator = project.get("creator_script") or {}
        if script.get("creator_verbatim") and creator.get("scenes"):
            return await self._creator_dialogues(project_id, script, chars, creator)

        script_words = sum(len(str(s_["narration_text"]).split()) for s_ in script["sections"])
        word_budget = max(20, round(script_words * 1.1))
        system_prompt = (
            "Split the script into structured multi-speaker dialogue lines using ONLY the "
            "provided speaker_key values. Re-use the script's own words: do NOT add new "
            "content, jokes or explanations, because the video length is fixed. Give lines to "
            "the characters whose personality fits; keep each line to one or two short "
            "sentences (under ~8 seconds spoken) so every line can be its own shot. "
            f"HARD LIMIT: at most {word_budget} words in total across all lines."
        )
        style = await load_project_style(self._project_repo._db, project)
        if style.dialogue_brief:
            system_prompt = f"{system_prompt} {style.dialogue_brief}"
        user_prompt = (
            f"Language: {project['language']}\n"
            f"Available Characters:\n{roster_desc}\n\n"
            f"Script Sections ({script_words} words):\n{sections_desc}"
        )

        result = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=AIDialogueConversionOutput,
        )
        parsed = result.parsed_json or {}
        produced = sum(len(str(d.get("text") or "").split()) for d in parsed.get("dialogues") or [])
        if produced > word_budget * 1.25:
            # The converter padded the script (run 2: 54 -> 100 words, 30 s -> 39 s). Ask once
            # more, showing it the overshoot.
            logger.info(
                "[Dialogues] %d words for a %d-word budget; asking for a tighter version",
                produced,
                word_budget,
            )
            retry = await self._executor.execute_structured(
                task_type=TaskType.STRUCTURE,
                system_prompt=system_prompt,
                user_prompt=(
                    f"{user_prompt}\n\nYour previous attempt used {produced} words; the limit is "
                    f"{word_budget}. Shorten every line, keep the meaning, stay under the limit."
                ),
                response_schema=AIDialogueConversionOutput,
            )
            if retry.parsed_json and retry.parsed_json.get("dialogues"):
                result = retry
                parsed = retry.parsed_json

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
                    "pause_after_ms": max(0, min(5000, int(item.get("pause_after_ms") or 350))),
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

        # The creator's cloned voice narrates (the lead voice); other characters keep theirs.
        clone_id = str(project.get("voice_clone_id") or "")
        if clone_id and await self._is_lead_voice(project["id"], char):
            return await self._clone_dialogue_audio(dialogue_id, dialogue, project, clone_id, text)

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
        spoken = speakable_text(text)
        try:
            for attempt in range(2):
                synth, _used = await run_with_fallback(
                    gemini_chain(voice_provider, voice_model, self._settings.voice_fallback_models),
                    lambda m: adapter.synthesize(
                        text=spoken,
                        voice_id=voice_id,
                        language=project["language"],
                        emotion=dialogue.get("emotion") or "neutral",
                        settings=vs,
                        model=m,
                        timeout_seconds=self._settings.request_timeout_seconds,
                    ),
                    label=f"voice line {dialogue.get('order_index', '')}",
                )
                limit = max_plausible_seconds(spoken)
                if synth.duration_seconds <= limit:
                    break
                # Far longer than the words can take: the voice said something else too
                # (e.g. read an instruction aloud). Never let that into the edit.
                logger.warning(
                    "[Voice] line %s is %.1fs, more than %.1fs is implausible; %s",
                    dialogue_id[:8],
                    synth.duration_seconds,
                    limit,
                    "retrying" if attempt == 0 else "giving up",
                )
            else:
                raise ProviderExecutionError(
                    f"The voice clip ({synth.duration_seconds:.1f}s) is far longer than this "
                    f"line can take to say ({limit:.1f}s max); it was rejected.",
                    code="VOICE_CLIP_IMPLAUSIBLE",
                    status_code=502,
                    retryable=True,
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
                "word_timings": [],
                "alignment_provider": None,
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
        await self._sync_voice_manifest(project["id"])
        return self._to_dialogue_response(updated)

    async def _is_lead_voice(self, project_id: str, char: dict[str, Any]) -> bool:
        cast = await self._cd_repo.list_project_characters(project_id)
        if not cast:
            return True
        lead = next(
            (c for c in cast if "narrat" in f"{c.get('speaker_key')} {c.get('role')}".lower()),
            cast[0],
        )
        return lead["id"] == char["id"]

    async def _clone_dialogue_audio(
        self,
        dialogue_id: str,
        dialogue: dict[str, Any],
        project: dict[str, Any],
        clone_id: str,
        text: str,
    ) -> DialogueResponse:
        service = VoiceCloneService(
            settings=self._settings,
            storage=self._storage,
            repo=VoiceCloneRepository(self._cd_repo._db),
            client=self._voice_clone_client,
        )
        spoken = speakable_text(text)
        try:
            audio, clone = await service.synthesize(clone_id, spoken)
        except StudioError as exc:
            await self._cd_repo.update_dialogue(
                dialogue_id, {"audio_status": "failed", "last_error": exc.message}
            )
            raise
        self._storage.ensure_project_dir(project["id"])
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project["id"]), "audio", sanitize_filename(f"{dialogue_id}.wav")
        )
        out_path.write_bytes(audio)
        cost = clone_cost(spoken)
        updated = await self._cd_repo.update_dialogue(
            dialogue_id,
            {
                "voice_id": f"clone:{clone['name']}",
                "voice_provider": "google_clone",
                "voice_model": CLONE_MODEL,
                "audio_file_path": str(out_path.relative_to(self._storage.root.parent)),
                "duration_seconds": round(wav_duration(audio), 3),
                "word_timings": [],
                "alignment_provider": None,
                "audio_status": "completed",
                "last_error": None,
                "cost_usd": cost,
            },
        )
        await self._rs_repo.record_cost_and_stage(
            project_id=project["id"],
            provider="google_clone",
            model=CLONE_MODEL,
            task_type=TaskType.VOICE.value,
            input_units=len(spoken),
            output_units=0,
            estimated_cost_usd=cost,
        )
        await self._sync_voice_manifest(project["id"])
        return self._to_dialogue_response(updated)

    def _get_transcription_adapter(self, provider: str | None = None):
        if self._transcription_factory is not None:
            return self._transcription_factory(provider or self._settings.transcription_provider)
        return build_transcription_adapter(self._settings, provider)

    def _resolve_disk_path(self, rel_or_abs: str) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self._storage.root.parent / p)

    async def _sync_voice_manifest(self, project_id: str) -> VoiceManifestResponse:
        dialogues = await self._cd_repo.list_dialogues(project_id)
        cursor = 0.0
        segments: list[VoiceSegmentManifest] = []
        used_provider: str | None = None

        for idx, d in enumerate(dialogues):
            dur = float(d.get("duration_seconds") or 0.0)
            pause = max(0.0, float(d.get("pause_after_ms") or 350) / 1000.0)
            seg_start = round(cursor, 3)
            seg_end = round(cursor + dur, 3)

            raw_words = d.get("word_timings") or []
            if d.get("alignment_provider"):
                used_provider = d["alignment_provider"]
            words = [
                WordTimingItem(
                    word=str(w["word"]),
                    start=round(seg_start + float(w["start"]), 3),
                    end=round(seg_start + float(w["end"]), 3),
                )
                for w in raw_words
                if w.get("word")
            ]
            segments.append(
                VoiceSegmentManifest(
                    id=f"segment-{idx + 1:03d}",
                    dialogue_id=d["id"],
                    speaker_id=d["speaker_id"],
                    speaker_key=d["speaker_key"],
                    speaker_name=d["speaker_name"],
                    text=d["text"],
                    audio_file=d.get("audio_file_path"),
                    start=seg_start,
                    end=seg_end,
                    duration_seconds=round(dur, 3),
                    words=words,
                    alignment_source=d.get("alignment_provider") or "unaligned",
                )
            )
            cursor = seg_end + pause if dur > 0 else seg_end

        manifest = VoiceManifestResponse(
            project_id=project_id,
            total_duration_seconds=round(segments[-1].end if segments else 0.0, 3),
            alignment_provider=used_provider,
            segments=segments,
        )
        self._artifacts.write_stage_artifact(
            project_id, "voice.json", manifest.model_dump(mode="json")
        )
        return manifest

    async def get_voice_manifest(self, project_id: str) -> VoiceManifestResponse:
        await self._project_repo.get_project(project_id)
        return await self._sync_voice_manifest(project_id)

    async def align_project_audio(
        self, project_id: str, payload: VoiceAlignRequest
    ) -> VoiceManifestResponse:
        project = await self._project_repo.get_project(project_id)
        summary = await self._cost_service.get_global_summary()
        if (
            summary.cost_tracking_enabled
            and summary.budget_exceeded
            and summary.require_approval_before_expensive_generation
            and not payload.override_budget
        ):
            raise BudgetExceededError(summary.current_month_actual_usd, summary.monthly_budget_usd)

        adapter = self._get_transcription_adapter()
        model = self._settings.transcription_model or "whisper-1"
        dialogues = await self._cd_repo.list_dialogues(project_id)

        # Align every line in parallel (high-limit model; pacing still applies).
        sem = asyncio.Semaphore(8)

        async def _align_one(d: dict[str, Any]) -> None:
            async with sem:
                await _align_body(d)

        async def _align_body(d: dict[str, Any]) -> None:
            if not d.get("audio_file_path"):
                return
            if d.get("word_timings") and not payload.overwrite_existing:
                return
            audio_path = self._resolve_disk_path(d["audio_file_path"])
            logger.info(
                "[Voice] Aligning dialogue=%s via %s/%s...",
                d["id"][:8],
                adapter.provider_name,
                model,
            )
            tr = None
            for attempt in range(1):
                try:
                    tr, _used = await run_with_fallback(
                        gemini_chain(
                            self._settings.transcription_provider,
                            model,
                            self._settings.transcription_fallback_models,
                        ),
                        lambda m, _p=audio_path, _d=d: adapter.transcribe_with_words(
                            audio_path=_p,
                            model=m,
                            language_hint=project.get("language"),
                            text_hint=_d.get("text"),
                            duration_hint=_d.get("duration_seconds"),
                            timeout_seconds=self._settings.request_timeout_seconds,
                        ),
                        label="word alignment",
                    )
                    break
                except ProviderExecutionError as exc:
                    if not exc.retryable or attempt >= 0:
                        raise
                    logger.warning(
                        "[Voice] Retrying alignment for dialogue=%s after %s...",
                        d["id"][:8],
                        exc.code,
                    )
                    await asyncio.sleep(0.5)
            assert tr is not None
            word_dicts = [{"word": w.word, "start": w.start, "end": w.end} for w in tr.words]
            await self._cd_repo.update_dialogue(
                d["id"],
                {
                    "word_timings": word_dicts,
                    "alignment_provider": tr.provider,
                    "duration_seconds": d.get("duration_seconds") or tr.duration_seconds,
                },
            )
            await self._rs_repo.record_cost_and_stage(
                project_id=project_id,
                provider=tr.provider,
                model=tr.model,
                task_type=TaskType.TRANSCRIPTION.value,
                input_units=len(tr.words),
                output_units=len(tr.words),
                estimated_cost_usd=tr.estimated_cost_usd,
            )

        await asyncio.gather(*(_align_one(d) for d in dialogues))

        self._artifacts.append_log(
            project_id,
            f"Completed word-level alignment via {adapter.provider_name}/{model}.",
        )
        return await self._sync_voice_manifest(project_id)

    async def upload_audio_for_project(
        self,
        *,
        project_id: str,
        filename: str,
        file_bytes: bytes,
        speaker_name: str = "Narrator",
    ) -> VoiceManifestResponse:
        """Mode 4 Audio-to-Video ingestion: save uploaded audio, transcribe words & seed segments."""
        project = await self._project_repo.get_project(project_id)
        if not file_bytes:
            raise StudioError("Uploaded audio file is empty.", code="EMPTY_UPLOAD", status_code=422)

        ext = Path(filename or "audio.mp3").suffix.lower()
        if ext not in {".mp3", ".wav", ".m4a", ".webm", ".ogg"}:
            raise StudioError(
                f"Unsupported audio format '{ext}'. Upload MP3, WAV, M4A, WEBM, or OGG.",
                code="UNSUPPORTED_FILE_FORMAT",
                status_code=422,
            )

        self._storage.ensure_project_dir(project_id)
        safe_name = sanitize_filename(f"uploaded_{uuid.uuid4().hex[:8]}{ext}")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "audio", safe_name
        )
        out_path.write_bytes(file_bytes)
        rel_path = str(out_path.relative_to(self._storage.root.parent))

        adapter = self._get_transcription_adapter()
        model = self._settings.transcription_model or "whisper-1"
        logger.info(
            "[Audio-to-Video] Transcribing uploaded audio '%s' via %s/%s...",
            safe_name,
            adapter.provider_name,
            model,
        )
        tr = await adapter.transcribe_with_words(
            audio_path=out_path,
            model=model,
            language_hint=project.get("language"),
            timeout_seconds=max(120, self._settings.request_timeout_seconds),
        )

        # Ensure narrator character exists for imported audio
        chars = await self._cd_repo.list_project_characters(project_id)
        if not chars:
            narrator = await self._cd_repo.create_character(
                project_id=project_id,
                fields={
                    "speaker_key": "narrator",
                    "name": speaker_name.strip() or "Narrator",
                    "role": "Primary Audio Speaker",
                    "description": "Uploaded audio narration track",
                    "gender_presentation": GenderPresentation.UNSPECIFIED.value,
                    "age_range": "adult",
                    "personality": "engaging",
                    "language": project["language"],
                    "voice_provider": self._settings.voice_provider,
                    "voice_id": "imported_audio",
                    "voice_model": self._settings.voice_model,
                    "voice_settings": VoiceSettingsSchema().model_dump(mode="json"),
                    "visual_reference": "",
                    "consistency_instructions": "",
                    "is_reusable": False,
                },
            )
        else:
            narrator = chars[0]

        segments = tr.segments or (
            [TranscriptionSegment(start=0.0, end=tr.duration_seconds, text=tr.text, words=tr.words)]
            if tr.text
            else []
        )
        existing = await self._cd_repo.list_dialogues(project_id)
        base_order = len(existing)

        for idx, seg in enumerate(segments):
            seg_dur = max(0.5, round(seg.end - seg.start, 3))
            rel_words = [
                {
                    "word": w.word,
                    "start": round(max(0.0, w.start - seg.start), 3),
                    "end": round(max(0.0, w.end - seg.start), 3),
                }
                for w in (seg.words or [])
            ]
            await self._cd_repo.create_dialogue(
                project_id=project_id,
                fields={
                    "script_id": "uploaded_audio",
                    "section_id": f"beat_{idx + 1}",
                    "order_index": base_order + idx,
                    "speaker_id": narrator["id"],
                    "speaker_name": narrator["name"],
                    "speaker_key": narrator["speaker_key"],
                    "text": seg.text,
                    "emotion": "neutral",
                    "pause_after_ms": 0 if len(segments) > 1 else 250,
                    "delivery_notes": "Imported from uploaded audio",
                    "voice_id": narrator.get("voice_id"),
                    "voice_provider": tr.provider,
                    "voice_model": tr.model,
                    "audio_file_path": rel_path if idx == 0 else None,
                    "duration_seconds": seg_dur,
                    "word_timings": rel_words,
                    "alignment_provider": tr.provider,
                    "audio_status": "completed",
                    "last_error": None,
                    "cost_usd": tr.estimated_cost_usd if idx == 0 else 0.0,
                },
            )

        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=tr.provider,
            model=tr.model,
            task_type=TaskType.TRANSCRIPTION.value,
            input_units=len(tr.words),
            output_units=len(tr.words),
            estimated_cost_usd=tr.estimated_cost_usd,
            new_stage=ProductionStage.STORYBOARD.value,
        )
        self._artifacts.append_log(
            project_id,
            f"Ingested uploaded audio '{safe_name}' -> {len(segments)} aligned segment(s).",
        )
        return await self._sync_voice_manifest(project_id)

    async def generate_all_project_audio(
        self, project_id: str, only_pending: bool = True
    ) -> BatchAudioGenerationResponse:
        await self._project_repo.get_project(project_id)
        dialogues = await self._cd_repo.list_dialogues(project_id)

        todo = [
            d
            for d in dialogues
            if not (
                only_pending and d.get("audio_status") == "completed" and d.get("audio_file_path")
            )
        ]
        # All lines at once: per-model pacing keeps each TTS model under its per-minute limit
        # and the fallback chain spreads the load across TTS models.
        sem = asyncio.Semaphore(6)

        async def _one(d: dict[str, Any]) -> BatchAudioResultItem:
            async with sem:
                try:
                    done = await self.generate_dialogue_audio(d["id"])
                    return BatchAudioResultItem(
                        dialogue_id=d["id"],
                        status="completed",
                        audio_url=done.audio_url,
                        duration_seconds=done.duration_seconds,
                    )
                except StudioError as exc:
                    return BatchAudioResultItem(
                        dialogue_id=d["id"], status="failed", error=exc.message
                    )

        results = list(await asyncio.gather(*(_one(d) for d in todo)))
        succeeded = sum(1 for r in results if r.status == "completed")
        failed = len(results) - succeeded

        return BatchAudioGenerationResponse(
            project_id=project_id,
            succeeded=succeeded,
            failed=failed,
            results=results,
        )
