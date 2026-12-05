"""Phase 5 centralized visual asset generation, caching, upload, and approval service."""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.exceptions import (
    BudgetExceededError,
    ProviderConfigurationError,
    ProviderExecutionError,
    StudioError,
    WorkflowPreconditionError,
)
from app.core.storage import StorageService, sanitize_filename
from app.core.subprocess_utils import run_subprocess
from app.providers.ffmpeg.renderer import (
    FFmpegEngineProtocol,
    RenderSceneInput,
    SubprocessFFmpegEngine,
)
from app.providers.image.adapters import build_image_adapter
from app.providers.music.adapters import build_music_adapter
from app.providers.registry import ProviderRegistry
from app.providers.resilience import gemini_chain, run_with_fallback
from app.providers.video.adapters import build_video_adapter
from app.repositories.asset_repo import AssetRepository
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.asset import (
    AnimateImageRequest,
    AssetApprovalRequest,
    AssetDetailResponse,
    AssetListResponse,
    GenerateVideoRequest,
    GenerateVisualRequest,
    LipSyncRequest,
)
from app.schemas.common import ApprovalStatus, AssetType, ProductionStage, TaskType
from app.services.project_context import user_reference_images
from app.services.project_service import CostService
from app.services.style_context import ensure_visual_prompt, load_project_style

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm"}
ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg"}
logger = logging.getLogger(__name__)


def compute_asset_cache_key(
    *,
    provider: str,
    model: str,
    asset_type: str,
    prompt: str,
    aspect_ratio: str,
    duration_seconds: int | None = None,
    reference_asset_ids: list[str] | None = None,
) -> str:
    payload = {
        "provider": provider,
        "model": model,
        "asset_type": asset_type,
        "prompt": prompt.strip(),
        "aspect_ratio": aspect_ratio,
        "duration_seconds": duration_seconds,
        "refs": sorted(reference_asset_ids or []),
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _validate_uploaded_bytes(filename: str, content: bytes, max_bytes: int) -> tuple[str, str, str]:
    """Validate extension, size, and magic bytes. Returns (ext, mime_type, asset_type)."""
    if not content:
        raise StudioError(
            "Uploaded file is empty or corrupt.",
            code="CORRUPT_UPLOAD",
            status_code=422,
        )
    if len(content) > max_bytes:
        raise StudioError(
            f"File exceeds maximum allowed upload size ({max_bytes // (1024 * 1024)} MB).",
            code="FILE_TOO_LARGE",
            status_code=413,
        )

    ext = Path(filename).suffix.lower()
    if ext in ALLOWED_IMAGE_EXTENSIONS:
        # Check PNG, JPEG, or WEBP magic bytes
        is_png = content.startswith(b"\x89PNG\r\n\x1a\n")
        is_jpg = content.startswith(b"\xff\xd8\xff")
        is_webp = content.startswith(b"RIFF") and content[8:12] == b"WEBP"
        if not (is_png or is_jpg or is_webp):
            raise StudioError(
                f"Uploaded image '{filename}' has corrupt or invalid image header.",
                code="CORRUPT_IMAGE",
                status_code=422,
            )
        mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
        return ext, mime, AssetType.IMAGE.value

    if ext in ALLOWED_VIDEO_EXTENSIONS:
        # Basic sanity check: MP4/MOV typically contains 'ftyp' or WebM starts with EBML 0x1A45DFA3
        is_ebml = content.startswith(b"\x1a\x45\xdf\xa3")
        is_mp4 = b"ftyp" in content[:32]
        if not (is_ebml or is_mp4):
            raise StudioError(
                f"Uploaded video '{filename}' has invalid or unsupported container bytes.",
                code="UNSUPPORTED_VIDEO_FORMAT",
                status_code=422,
            )
        mime = "video/webm" if ext == ".webm" else "video/mp4"
        return ext, mime, AssetType.VIDEO_CLIP.value

    if ext in ALLOWED_AUDIO_EXTENSIONS:
        mime_map = {
            ".mp3": "audio/mpeg",
            ".wav": "audio/wav",
            ".m4a": "audio/mp4",
            ".ogg": "audio/ogg",
        }
        return ext, mime_map[ext], AssetType.AUDIO.value

    raise StudioError(
        f"Unsupported file format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS | ALLOWED_VIDEO_EXTENSIONS | ALLOWED_AUDIO_EXTENSIONS))}.",
        code="UNSUPPORTED_FILE_FORMAT",
        status_code=422,
    )


class AssetService:
    """Manages AI visual generation, caching, uploads, replacement, and approvals."""

    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        project_repo: ProjectRepository,
        rs_repo: ResearchScriptRepository,
        sb_repo: StoryboardRepository,
        asset_repo: AssetRepository,
        cost_service: CostService,
        image_adapter_factory: Any = None,
        video_adapter_factory: Any = None,
        ffmpeg_engine: FFmpegEngineProtocol | None = None,
        cd_repo: CharacterDialogueRepository | None = None,
        lipsync_adapter_factory: Any = None,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._sb_repo = sb_repo
        self._asset_repo = asset_repo
        self._cost_service = cost_service
        self._image_factory = image_adapter_factory
        self._video_factory = video_adapter_factory
        self._ffmpeg = ffmpeg_engine or SubprocessFFmpegEngine(settings)
        self._cd_repo = cd_repo
        self._lipsync_factory = lipsync_adapter_factory

    def _to_response(self, doc: dict[str, Any], *, cache_hit: bool = False) -> AssetDetailResponse:
        filename = Path(doc["output_path"]).name
        file_url = f"/api/v1/assets/files/{doc['project_id']}/{filename}"
        return AssetDetailResponse(
            **doc,
            cache_hit=cache_hit,
            file_url=file_url,
        )

    async def _check_budget(self, override_budget: bool) -> None:
        summary = await self._cost_service.get_global_summary()
        if (
            summary.cost_tracking_enabled
            and summary.budget_exceeded
            and summary.require_approval_before_expensive_generation
            and not override_budget
        ):
            raise BudgetExceededError(summary.current_month_actual_usd, summary.monthly_budget_usd)

    def _resolve_disk_path(self, output_path: str) -> Path:
        p = Path(output_path)
        if p.is_absolute():
            return p
        return self._storage.root.parent / p

    async def _resolve_character_consistency(
        self, project_id: str, scene: dict[str, Any]
    ) -> tuple[str, list[str], bytes | None]:
        """Return (consistency_prompt_suffix, ref_asset_ids, primary_ref_bytes)."""
        if self._cd_repo is None:
            return "", [], None
        scene_char_keys = {
            str(c).strip().lower() for c in (scene.get("characters") or []) if str(c).strip()
        }
        if not scene_char_keys and not scene.get("character_reference"):
            return "", [], None

        chars = await self._cd_repo.list_project_characters(project_id)
        matched = [
            ch
            for ch in chars
            if str(ch.get("speaker_key") or "").lower() in scene_char_keys
            or str(ch.get("name") or "").lower() in scene_char_keys
            or str(ch.get("id") or "").lower() in scene_char_keys
        ]
        notes: list[str] = []
        ref_urls: set[str] = set()
        for ch in matched:
            lock = (ch.get("consistency_instructions") or ch.get("description") or "").strip()
            if lock:
                notes.append(f"{ch['name']}: {lock}")
            if ch.get("visual_reference"):
                ref_urls.add(str(ch["visual_reference"]))

        if scene.get("character_reference"):
            notes.append(str(scene["character_reference"]).strip())

        ref_ids: list[str] = []
        primary_bytes: bytes | None = None
        if ref_urls:
            proj_assets = await self._asset_repo.list_project_assets(project_id)
            for asset in proj_assets:
                if asset.get("asset_type") == AssetType.CHARACTER_REFERENCE.value:
                    fname = Path(asset["output_path"]).name
                    if any(fname in u or asset["output_path"] in u for u in ref_urls):
                        ref_ids.append(asset["id"])
                        if primary_bytes is None:
                            p = self._resolve_disk_path(asset["output_path"])
                            if p.exists() and str(asset.get("mime_type") or "").startswith(
                                "image/"
                            ):
                                primary_bytes = p.read_bytes()

        suffix = f" Character consistency lock: {'; '.join(notes)}." if notes else ""
        return suffix, ref_ids, primary_bytes

    async def _downscaled_reference(self, path: Path, max_side: int = 1280) -> bytes:
        """JPEG copy of a reference frame no larger than `max_side` (falls back to original)."""
        try:
            ffmpeg_exe = self._ffmpeg.check_installed()[0]
            out = path.with_name(f"{path.stem}_ref{max_side}.jpg")
            if not out.exists():
                rc, _o, _e = await run_subprocess(
                    [
                        ffmpeg_exe,
                        "-y",
                        "-i",
                        str(path),
                        "-vf",
                        f"scale='min({max_side},iw)':'min({max_side},ih)':force_original_aspect_ratio=decrease",
                        "-q:v",
                        "3",
                        str(out),
                    ],
                    timeout=60,
                    timeout_code="FFMPEG_TIMEOUT",
                    timeout_label="reference downscale",
                )
                if rc != 0 or not out.exists():
                    return path.read_bytes()
            return out.read_bytes()
        except Exception:
            return path.read_bytes()

    async def _character_reference_images(
        self, project_id: str, scene: dict[str, Any], limit: int = 3
    ) -> list[bytes]:
        """Reference-sheet images of the on-camera characters in this scene (for consistency)."""
        if self._cd_repo is None:
            return []
        keys = {str(c).strip().lower() for c in (scene.get("characters") or []) if str(c).strip()}
        if not keys:
            return []
        chars = await self._cd_repo.list_project_characters(project_id)
        wanted = [
            str(ch.get("visual_reference") or "")
            for ch in chars
            if (
                str(ch.get("speaker_key") or "").lower() in keys
                or str(ch.get("name") or "").lower() in keys
            )
            and ch.get("visual_reference")
            and ch.get("on_camera", True)
        ]
        if not wanted:
            return []
        out: list[bytes] = []
        for asset in await self._asset_repo.list_project_assets(project_id):
            if asset.get("asset_type") != AssetType.CHARACTER_REFERENCE.value:
                continue
            fname = Path(asset["output_path"]).name
            if not any(fname in w for w in wanted):
                continue
            path = self._resolve_disk_path(asset["output_path"])
            if path.exists():
                out.append(path.read_bytes())
            if len(out) >= limit:
                break
        return out

    async def generate_project_music(
        self, project_id: str, prompt: str, *, music_adapter_factory: Any = None
    ) -> AssetDetailResponse:
        """Generate (or reuse) the background score for a project."""
        provider = self._settings.music_provider or "gemini"
        model = self._settings.music_model or "lyria-3-clip-preview"
        cache_key = compute_asset_cache_key(
            provider=provider,
            model=model,
            asset_type=AssetType.AUDIO.value,
            prompt=prompt,
            aspect_ratio="audio",
        )
        cached = await self._asset_repo.find_cached_asset(
            project_id=project_id, cache_key=cache_key
        )
        if cached and self._resolve_disk_path(cached["output_path"]).exists():
            return self._to_response(cached, cache_hit=True)
        adapter = (
            music_adapter_factory(provider)
            if music_adapter_factory is not None
            else build_music_adapter(self._settings, provider)
        )
        res, _used = await run_with_fallback(
            gemini_chain(provider, model, self._settings.music_fallback_models),
            lambda m: adapter.generate_music(prompt=prompt, model=m),
            label="music score",
        )
        self._storage.ensure_project_dir(project_id)
        fname = sanitize_filename(f"music_{uuid.uuid4().hex[:8]}.{res.file_extension}")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", fname
        )
        out_path.write_bytes(res.audio_bytes)
        doc = await self._asset_repo.create_asset(
            {
                "project_id": project_id,
                "scene_id": None,
                "asset_type": AssetType.AUDIO.value,
                "provider": res.provider,
                "model": res.model,
                "prompt": prompt,
                "reference_asset_ids": [],
                "cache_key": cache_key,
                "output_path": str(out_path.relative_to(self._storage.root.parent)),
                "mime_type": res.mime_type,
                "width": None,
                "height": None,
                "duration_seconds": res.duration_seconds,
                "status": "completed",
                "approval_status": ApprovalStatus.APPROVED.value,
                "cost_usd": res.estimated_cost_usd,
                "is_reusable": False,
            }
        )
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=res.provider,
            model=res.model,
            task_type=TaskType.VOICE.value,
            input_units=1,
            output_units=1,
            estimated_cost_usd=res.estimated_cost_usd,
            new_stage=ProductionStage.ASSETS.value,
        )
        return self._to_response(doc, cache_hit=False)

    async def generate_scene_visual(
        self, scene_id: str, payload: GenerateVisualRequest
    ) -> AssetDetailResponse:
        scene = await self._sb_repo.get_scene(scene_id)
        project_id = scene["project_id"]
        project = await self._project_repo.get_project(project_id)

        base_prompt = (payload.prompt_override or ensure_visual_prompt(scene)).strip()
        style = await load_project_style(self._project_repo._db, project)
        style_suffix = style.image_style_suffix()
        if style_suffix and style_suffix.strip() not in base_prompt:
            base_prompt = f"{base_prompt}{style_suffix}"

        char_ref_ids: list[str] = []
        prompt = base_prompt
        if payload.use_character_reference:
            char_suffix, char_ref_ids, _ = await self._resolve_character_consistency(
                project_id, scene
            )
            if char_suffix and char_suffix.strip() not in base_prompt:
                prompt = f"{base_prompt}{char_suffix}"
        if payload.continuity_context and payload.continuity_context.strip():
            prompt = f"{prompt} Scene continuity: {payload.continuity_context.strip()}"

        provider = self._settings.image_provider or "mock"
        model = self._settings.image_model or "mock-image-v1"
        aspect = scene.get("aspect_ratio") or "16:9"
        cache_key = compute_asset_cache_key(
            provider=provider,
            model=model,
            asset_type=payload.asset_type.value,
            prompt=prompt,
            aspect_ratio=aspect,
            reference_asset_ids=char_ref_ids,
        )

        if not payload.force_regenerate:
            cached = await self._asset_repo.find_cached_asset(
                project_id=project_id, cache_key=cache_key
            )
            if cached and self._resolve_disk_path(cached["output_path"]).exists():
                logger.info("[Assets] Scene '%s': cache HIT for image asset.", scene["title"])
                return self._to_response(cached, cache_hit=True)

        await self._check_budget(payload.override_budget)
        logger.info(
            "[Assets] Scene '%s': generating image (%s/%s, aspect=%s)...",
            scene["title"],
            provider,
            model,
            aspect,
        )

        adapter = (
            self._image_factory(provider)
            if self._image_factory is not None
            else build_image_adapter(self._settings, provider)
        )
        ref_images = (
            await self._character_reference_images(project_id, scene)
            if payload.use_character_reference
            else []
        )
        # The creator's own subject/style/logo images keep every frame on-brief.
        ref_images += await user_reference_images(
            self._asset_repo, self._storage, project_id, limit=max(0, 3 - len(ref_images))
        )
        image_kwargs: dict[str, Any] = {}
        if ref_images:
            image_kwargs["reference_images"] = ref_images
        res, _used = await run_with_fallback(
            gemini_chain(provider, model, self._settings.image_fallback_models),
            lambda m: adapter.generate_image(
                prompt=prompt,
                aspect_ratio=aspect,
                model=m,
                timeout_seconds=self._settings.request_timeout_seconds,
                **image_kwargs,
            ),
            label=f"keyframe '{scene['title']}'",
        )

        self._storage.ensure_project_dir(project_id)
        fname = sanitize_filename(f"scene_{scene_id}_{uuid.uuid4().hex[:8]}.{res.file_extension}")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", fname
        )
        out_path.write_bytes(res.image_bytes)
        rel_path = str(out_path.relative_to(self._storage.root.parent))

        doc = await self._asset_repo.create_asset(
            {
                "project_id": project_id,
                "scene_id": scene_id,
                "asset_type": payload.asset_type.value,
                "provider": res.provider,
                "model": res.model,
                "prompt": prompt,
                "reference_asset_ids": char_ref_ids,
                "cache_key": cache_key,
                "output_path": rel_path,
                "mime_type": res.mime_type,
                "width": res.width,
                "height": res.height,
                "duration_seconds": None,
                "status": "completed",
                "approval_status": ApprovalStatus.PENDING.value,
                "cost_usd": res.estimated_cost_usd,
                "is_reusable": payload.is_reusable,
            }
        )
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=res.provider,
            model=res.model,
            task_type=TaskType.IMAGE.value,
            input_units=1,
            output_units=1,
            estimated_cost_usd=res.estimated_cost_usd,
            new_stage=ProductionStage.ASSETS.value,
        )
        return self._to_response(doc, cache_hit=False)

    async def generate_scene_video(
        self, scene_id: str, payload: GenerateVideoRequest
    ) -> AssetDetailResponse:
        scene = await self._sb_repo.get_scene(scene_id)
        project_id = scene["project_id"]
        project = await self._project_repo.get_project(project_id)

        # Approval gate for expensive AI video generation
        if (
            self._settings.require_approval_before_expensive_generation
            and not payload.confirm_expensive
            and not project.get("autonomous_mode")
        ):
            sb_pair = await self._sb_repo.get_latest_storyboard(project_id)
            sb_approved = sb_pair is not None and sb_pair[0].get("status") == "approved"
            scene_approved = scene.get("approval_status") == "approved"
            if not (sb_approved or scene_approved):
                raise WorkflowPreconditionError(
                    "Approval required before expensive AI video generation.",
                    code="APPROVAL_REQUIRED",
                    recovery_hint="Approve the storyboard or confirm expensive generation.",
                )

        prompt = (payload.prompt_override or ensure_visual_prompt(scene)).strip()
        style = await load_project_style(self._project_repo._db, project)
        style_suffix = style.image_style_suffix()
        if style_suffix and style_suffix.strip() not in prompt:
            prompt = f"{prompt}{style_suffix}"

        ref_bytes: bytes | None = None
        ref_ids: list[str] = []
        if payload.use_character_reference:
            char_suffix, char_ref_ids, char_ref_bytes = await self._resolve_character_consistency(
                project_id, scene
            )
            if char_suffix and char_suffix.strip() not in prompt:
                prompt = f"{prompt}{char_suffix}"
            ref_ids.extend(char_ref_ids)
            if payload.reference_asset_id is None and char_ref_bytes is not None:
                ref_bytes = char_ref_bytes

        if payload.reference_asset_id:
            ref_asset = await self._asset_repo.get_asset(payload.reference_asset_id)
            ref_path = self._resolve_disk_path(ref_asset["output_path"])
            if not ref_path.exists():
                raise StudioError(
                    f"Reference image '{payload.reference_asset_id}' is missing from storage.",
                    code="MISSING_REFERENCE_IMAGE",
                    status_code=422,
                )
            ref_bytes = await self._downscaled_reference(ref_path)
            if payload.reference_asset_id not in ref_ids:
                ref_ids.append(payload.reference_asset_id)

        provider = self._settings.video_provider or "mock"
        model = self._settings.video_model or "mock-video-v1"
        aspect = scene.get("aspect_ratio") or "16:9"
        dur = payload.duration_seconds or min(8, max(4, int(scene.get("duration_seconds") or 6)))

        cache_key = compute_asset_cache_key(
            provider=provider,
            model=model,
            asset_type=AssetType.VIDEO_CLIP.value,
            prompt=prompt,
            aspect_ratio=aspect,
            duration_seconds=dur,
            reference_asset_ids=ref_ids,
        )

        if not payload.force_regenerate:
            cached = await self._asset_repo.find_cached_asset(
                project_id=project_id, cache_key=cache_key
            )
            if cached and self._resolve_disk_path(cached["output_path"]).exists():
                logger.info("[Assets] Scene '%s': cache HIT for video asset.", scene["title"])
                return self._to_response(cached, cache_hit=True)

        await self._check_budget(payload.override_budget)
        if self._video_factory is None and provider != "mock":
            status = ProviderRegistry(self._settings).evaluate_task(TaskType.VIDEO)
            if not status.is_valid:
                raise ProviderConfigurationError(
                    status.message,
                    code=status.status.upper(),
                    details={
                        "provider": status.provider,
                        "model": status.model,
                        "supported_capabilities": status.supported_capabilities,
                    },
                )

        adapter = (
            self._video_factory(provider)
            if self._video_factory is not None
            else build_video_adapter(self._settings, provider)
        )
        if ref_bytes is not None and not getattr(adapter, "supports_image_to_video", True):
            raise ProviderExecutionError(
                f"Video provider '{provider}' does not support image-to-video reference frames.",
                code="UNSUPPORTED_CAPABILITY",
                status_code=422,
                recovery_hint="Remove reference_asset_id or animate the image using Ken Burns motion.",
            )

        logger.info(
            "[Assets] Scene '%s': generating AI video clip (%s/%s, aspect=%s, %ss)...",
            scene["title"],
            provider,
            model,
            aspect,
            dur,
        )
        res, _used = await run_with_fallback(
            gemini_chain(provider, model, self._settings.video_fallback_models),
            lambda m: adapter.generate_video(
                prompt=prompt,
                aspect_ratio=aspect,
                duration_seconds=dur,
                model=m,
                reference_image_bytes=ref_bytes,
                # AI video renders routinely take minutes; the text-call timeout is far too short.
                timeout_seconds=max(600, int(self._settings.request_timeout_seconds)),
            ),
            label=f"video clip '{scene['title']}'",
        )

        self._storage.ensure_project_dir(project_id)
        fname = sanitize_filename(f"video_{scene_id}_{uuid.uuid4().hex[:8]}.{res.file_extension}")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", fname
        )
        out_path.write_bytes(res.video_bytes)
        rel_path = str(out_path.relative_to(self._storage.root.parent))

        doc = await self._asset_repo.create_asset(
            {
                "project_id": project_id,
                "scene_id": scene_id,
                "asset_type": AssetType.VIDEO_CLIP.value,
                "provider": res.provider,
                "model": res.model,
                "prompt": prompt,
                "reference_asset_ids": ref_ids,
                "cache_key": cache_key,
                "output_path": rel_path,
                "mime_type": res.mime_type,
                "width": res.width,
                "height": res.height,
                "duration_seconds": res.duration_seconds,
                "status": "completed",
                "approval_status": ApprovalStatus.PENDING.value,
                "cost_usd": res.estimated_cost_usd,
                "is_reusable": payload.is_reusable,
            }
        )
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=res.provider,
            model=res.model,
            task_type=TaskType.VIDEO.value,
            input_units=int(res.duration_seconds),
            output_units=1,
            estimated_cost_usd=res.estimated_cost_usd,
            new_stage=ProductionStage.ASSETS.value,
        )
        return self._to_response(doc, cache_hit=False)

    async def animate_scene_image(
        self, scene_id: str, payload: AnimateImageRequest
    ) -> AssetDetailResponse:
        """Turn an existing scene image into a smooth 1080p Ken Burns MP4 motion clip."""
        scene = await self._sb_repo.get_scene(scene_id)
        project_id = scene["project_id"]
        await self._project_repo.get_project(project_id)

        source_asset: dict[str, Any] | None = None
        if payload.image_asset_id:
            source_asset = await self._asset_repo.get_asset(payload.image_asset_id)
        else:
            project_assets = await self._asset_repo.list_project_assets(project_id)
            for asset in project_assets:
                if asset.get("scene_id") == scene_id and str(
                    asset.get("mime_type") or ""
                ).startswith("image/"):
                    source_asset = asset
                    break

        if not source_asset:
            raise StudioError(
                f"Scene '{scene['title']}' has no generated or uploaded image to animate.",
                code="MISSING_SOURCE_IMAGE",
                status_code=422,
                recovery_hint="Generate or upload a scene image first, then animate it.",
            )

        img_path = self._resolve_disk_path(source_asset["output_path"])
        if not img_path.exists():
            raise StudioError(
                "Source scene image file is missing from disk.",
                code="MISSING_SOURCE_IMAGE",
                status_code=422,
            )

        camera_movement = (
            payload.camera_movement or scene.get("camera_movement") or "Slow push-in"
        ).strip()
        duration_sec = float(
            payload.duration_seconds or max(3, int(scene.get("duration_seconds") or 6))
        )
        aspect = scene.get("aspect_ratio") or "16:9"
        w, h = (
            (1080, 1920)
            if aspect == "9:16"
            else ((1080, 1080) if aspect == "1:1" else (1920, 1080))
        )

        cache_key = compute_asset_cache_key(
            provider="ffmpeg_ken_burns",
            model=camera_movement.lower(),
            asset_type=AssetType.VIDEO_CLIP.value,
            prompt=f"{source_asset['id']}:{camera_movement}:fps={payload.fps}",
            aspect_ratio=aspect,
            duration_seconds=int(round(duration_sec)),
            reference_asset_ids=[source_asset["id"]],
        )
        if not payload.force_regenerate:
            cached = await self._asset_repo.find_cached_asset(
                project_id=project_id, cache_key=cache_key
            )
            if cached and self._resolve_disk_path(cached["output_path"]).exists():
                return self._to_response(cached, cache_hit=True)

        self._storage.ensure_project_dir(project_id)
        fname = sanitize_filename(f"motion_{scene_id}_{uuid.uuid4().hex[:8]}.mp4")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", fname
        )
        await self._ffmpeg.render_scene_segment(
            scene=RenderSceneInput(
                scene_id=scene_id,
                order_index=int(scene.get("order_index") or 0),
                duration_seconds=duration_sec,
                visual_path=img_path,
                is_video=False,
                camera_movement=camera_movement,
            ),
            output_path=out_path,
            width=w,
            height=h,
            fps=payload.fps,
            crf=20,
        )
        rel_path = str(out_path.relative_to(self._storage.root.parent))
        doc = await self._asset_repo.create_asset(
            {
                "project_id": project_id,
                "scene_id": scene_id,
                "asset_type": AssetType.VIDEO_CLIP.value,
                "provider": "ffmpeg_ken_burns",
                "model": camera_movement,
                "prompt": f"Ken Burns ({camera_movement}) from image {source_asset['id'][:8]}",
                "reference_asset_ids": [source_asset["id"]],
                "cache_key": cache_key,
                "output_path": rel_path,
                "mime_type": "video/mp4",
                "width": w,
                "height": h,
                "duration_seconds": duration_sec,
                "status": "completed",
                "approval_status": ApprovalStatus.PENDING.value,
                "cost_usd": 0.0,
                "is_reusable": payload.is_reusable,
            }
        )
        return self._to_response(doc, cache_hit=False)

    async def upload_project_asset(
        self,
        *,
        project_id: str,
        filename: str,
        content: bytes,
        scene_id: str | None = None,
        asset_type_override: str | None = None,
        is_reusable: bool = True,
    ) -> AssetDetailResponse:
        await self._project_repo.get_project(project_id)
        max_bytes = self._settings.max_upload_mb * 1024 * 1024
        ext, mime, detected_type = _validate_uploaded_bytes(filename, content, max_bytes)
        final_type = asset_type_override or detected_type

        self._storage.ensure_project_dir(project_id)
        safe_name = sanitize_filename(f"upload_{uuid.uuid4().hex[:8]}_{Path(filename).stem}{ext}")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", safe_name
        )
        out_path.write_bytes(content)
        rel_path = str(out_path.relative_to(self._storage.root.parent))

        doc = await self._asset_repo.create_asset(
            {
                "project_id": project_id,
                "scene_id": scene_id,
                "asset_type": final_type,
                "provider": "user_upload",
                "model": "manual",
                "prompt": None,
                "reference_asset_ids": [],
                "cache_key": None,
                "output_path": rel_path,
                "mime_type": mime,
                "width": None,
                "height": None,
                "duration_seconds": None,
                "status": "completed",
                "approval_status": ApprovalStatus.APPROVED.value,
                "cost_usd": 0.0,
                "is_reusable": is_reusable,
            }
        )
        return self._to_response(doc)

    async def replace_asset_file(
        self, *, asset_id: str, filename: str, content: bytes
    ) -> AssetDetailResponse:
        current = await self._asset_repo.get_asset(asset_id)
        max_bytes = self._settings.max_upload_mb * 1024 * 1024
        ext, mime, detected_type = _validate_uploaded_bytes(filename, content, max_bytes)

        project_id = current["project_id"]
        self._storage.ensure_project_dir(project_id)
        safe_name = sanitize_filename(f"replaced_{uuid.uuid4().hex[:8]}{ext}")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", safe_name
        )
        out_path.write_bytes(content)
        rel_path = str(out_path.relative_to(self._storage.root.parent))

        updated = await self._asset_repo.update_asset(
            asset_id,
            {
                "output_path": rel_path,
                "mime_type": mime,
                "asset_type": detected_type,
                "provider": "user_upload",
                "model": "manual",
                "cache_key": None,
                "approval_status": ApprovalStatus.APPROVED.value,
            },
        )
        return self._to_response(updated)

    async def list_project_assets(self, project_id: str) -> AssetListResponse:
        await self._project_repo.get_project(project_id)
        docs = await self._asset_repo.list_project_assets(project_id)
        items = [self._to_response(d) for d in docs]
        return AssetListResponse(items=items, total=len(items))

    async def list_reusable_assets(self) -> AssetListResponse:
        docs = await self._asset_repo.list_reusable_assets()
        items = [self._to_response(d) for d in docs]
        return AssetListResponse(items=items, total=len(items))

    async def import_asset_to_project(
        self, project_id: str, asset_id: str, scene_id: str | None = None
    ) -> AssetDetailResponse:
        await self._project_repo.get_project(project_id)
        src = await self._asset_repo.get_asset(asset_id)
        src_path = self._resolve_disk_path(src["output_path"])
        if not src_path.exists():
            raise StudioError(
                "Source asset file no longer exists on disk.",
                code="MISSING_ASSET_FILE",
                status_code=404,
            )

        self._storage.ensure_project_dir(project_id)
        safe_name = sanitize_filename(f"imported_{uuid.uuid4().hex[:8]}{src_path.suffix}")
        dest = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", safe_name
        )
        dest.write_bytes(src_path.read_bytes())
        rel_path = str(dest.relative_to(self._storage.root.parent))

        doc = await self._asset_repo.create_asset(
            {
                "project_id": project_id,
                "scene_id": scene_id,
                "asset_type": src["asset_type"],
                "provider": src["provider"],
                "model": src["model"],
                "prompt": src.get("prompt"),
                "reference_asset_ids": [asset_id],
                "cache_key": src.get("cache_key"),
                "output_path": rel_path,
                "mime_type": src.get("mime_type", "application/octet-stream"),
                "width": src.get("width"),
                "height": src.get("height"),
                "duration_seconds": src.get("duration_seconds"),
                "status": "completed",
                "approval_status": ApprovalStatus.APPROVED.value,
                "cost_usd": 0.0,
                "is_reusable": False,
            }
        )
        return self._to_response(doc, cache_hit=True)

    async def set_asset_approval(
        self, asset_id: str, payload: AssetApprovalRequest
    ) -> AssetDetailResponse:
        updated = await self._asset_repo.update_asset(
            asset_id, {"approval_status": payload.approval_status.value}
        )
        return self._to_response(updated)

    async def delete_asset(self, asset_id: str) -> None:
        doc = await self._asset_repo.get_asset(asset_id)
        path = self._resolve_disk_path(doc["output_path"])
        await self._asset_repo.delete_asset(asset_id)
        if path.exists() and path.is_file() and path.resolve().is_relative_to(self._storage.root):
            path.unlink()

    async def get_asset_file_info(self, asset_id: str) -> tuple[Path, str, str]:
        doc = await self._asset_repo.get_asset(asset_id)
        path = self._resolve_disk_path(doc["output_path"])
        if not path.exists():
            raise StudioError(
                "Asset file missing on disk.",
                code="MISSING_ASSET_FILE",
                status_code=404,
            )
        return path, doc.get("mime_type", "application/octet-stream"), path.name

    async def generate_lip_sync(
        self, scene_id: str, payload: LipSyncRequest
    ) -> AssetDetailResponse:
        """Capability-gated character lip-sync: never fabricates lip-sync without a configured provider."""
        scene = await self._sb_repo.get_scene(scene_id)
        project_id = scene["project_id"]
        await self._project_repo.get_project(project_id)

        audio_path: Path | None = None
        if self._cd_repo is not None:
            dialogues = await self._cd_repo.list_dialogues(project_id)
            target_dlg = None
            if payload.dialogue_id:
                target_dlg = next(
                    (d for d in dialogues if d.get("id") == payload.dialogue_id), None
                )
            else:
                linked = set(scene.get("dialogue_ids") or [])
                target_dlg = next(
                    (
                        d
                        for d in dialogues
                        if d.get("audio_file_path") and (not linked or d.get("id") in linked)
                    ),
                    None,
                )
            if target_dlg and target_dlg.get("audio_file_path"):
                candidate = self._resolve_disk_path(target_dlg["audio_file_path"])
                if candidate.exists():
                    audio_path = candidate

        if audio_path is None:
            raise StudioError(
                f"Scene '{scene['title']}' has no generated dialogue audio for lip-sync.",
                code="MISSING_SOURCE_AUDIO",
                status_code=422,
                recovery_hint="Generate voiceover audio in the Characters & Audio step first.",
            )

        avatar_asset: dict[str, Any] | None = None
        if payload.avatar_asset_id:
            avatar_asset = await self._asset_repo.get_asset(payload.avatar_asset_id)
        else:
            assets = await self._asset_repo.list_project_assets(project_id)
            avatar_asset = next(
                (
                    a
                    for a in assets
                    if str(a.get("mime_type") or "").startswith("image/")
                    and (
                        a.get("scene_id") == scene_id
                        or a.get("asset_type") == AssetType.CHARACTER_REFERENCE.value
                    )
                ),
                None,
            )
        if not avatar_asset or not self._resolve_disk_path(avatar_asset["output_path"]).exists():
            raise StudioError(
                f"Scene '{scene['title']}' has no character avatar or reference image on disk.",
                code="MISSING_AVATAR_VISUAL",
                status_code=422,
                recovery_hint="Generate a character reference sheet or scene image first.",
            )

        provider = (self._settings.lipsync_provider or "").strip().lower()
        api_key = self._settings.get_provider_api_key("lipsync")
        if self._lipsync_factory is None and (not provider or not api_key):
            raise ProviderConfigurationError(
                "Lip-sync generation is disabled because no dedicated lip-sync provider is configured.",
                code="LIPSYNC_NOT_CONFIGURED",
                recovery_hint=(
                    "Configure LIPSYNC_PROVIDER and LIPSYNC_API_KEY in .env, or render character scenes "
                    "with narrator voiceover and subtitles."
                ),
            )

        adapter = self._lipsync_factory(provider or "custom")
        avatar_bytes = self._resolve_disk_path(avatar_asset["output_path"]).read_bytes()
        audio_bytes = audio_path.read_bytes()
        res = await adapter.generate_lip_sync(
            avatar_bytes=avatar_bytes,
            audio_bytes=audio_bytes,
            model=self._settings.lipsync_model or "lipsync-v1",
            timeout_seconds=self._settings.request_timeout_seconds,
        )

        self._storage.ensure_project_dir(project_id)
        fname = sanitize_filename(f"lipsync_{scene_id}_{uuid.uuid4().hex[:8]}.mp4")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", fname
        )
        out_path.write_bytes(res.video_bytes)
        rel_path = str(out_path.relative_to(self._storage.root.parent))
        doc = await self._asset_repo.create_asset(
            {
                "project_id": project_id,
                "scene_id": scene_id,
                "asset_type": AssetType.VIDEO_CLIP.value,
                "provider": res.provider,
                "model": res.model,
                "prompt": f"Lip-synced character video for scene {scene['title']}",
                "reference_asset_ids": [avatar_asset["id"]],
                "cache_key": None,
                "output_path": rel_path,
                "mime_type": res.mime_type,
                "width": res.width,
                "height": res.height,
                "duration_seconds": res.duration_seconds,
                "status": "completed",
                "approval_status": ApprovalStatus.PENDING.value,
                "cost_usd": res.estimated_cost_usd,
                "is_reusable": False,
            }
        )
        return self._to_response(doc, cache_hit=False)
