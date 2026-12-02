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
    StudioError,
    WorkflowPreconditionError,
)
from app.core.storage import StorageService, sanitize_filename
from app.providers.image.adapters import build_image_adapter
from app.providers.video.adapters import build_video_adapter
from app.repositories.asset_repo import AssetRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.asset import (
    AssetApprovalRequest,
    AssetDetailResponse,
    AssetListResponse,
    GenerateVideoRequest,
    GenerateVisualRequest,
)
from app.schemas.common import ApprovalStatus, AssetType, ProductionStage, TaskType
from app.services.project_service import CostService

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm"}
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

    raise StudioError(
        f"Unsupported file format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_IMAGE_EXTENSIONS | ALLOWED_VIDEO_EXTENSIONS))}.",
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

    async def generate_scene_visual(
        self, scene_id: str, payload: GenerateVisualRequest
    ) -> AssetDetailResponse:
        scene = await self._sb_repo.get_scene(scene_id)
        project_id = scene["project_id"]
        await self._project_repo.get_project(project_id)

        prompt = (payload.prompt_override or scene.get("visual_prompt") or "").strip()
        if not prompt:
            raise StudioError(
                f"Scene '{scene['title']}' is missing a visual prompt.",
                code="MISSING_VISUAL_PROMPT",
                status_code=422,
                recovery_hint="Edit the scene visual prompt or pass prompt_override.",
            )

        provider = self._settings.image_provider or "mock"
        model = self._settings.image_model or "mock-image-v1"
        aspect = scene.get("aspect_ratio") or "16:9"
        cache_key = compute_asset_cache_key(
            provider=provider,
            model=model,
            asset_type=payload.asset_type.value,
            prompt=prompt,
            aspect_ratio=aspect,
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
        res = await adapter.generate_image(
            prompt=prompt,
            aspect_ratio=aspect,
            model=model,
            timeout_seconds=self._settings.request_timeout_seconds,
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
                "reference_asset_ids": [],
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
        await self._project_repo.get_project(project_id)

        # Approval gate for expensive AI video generation
        if (
            self._settings.require_approval_before_expensive_generation
            and not payload.confirm_expensive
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

        prompt = (payload.prompt_override or scene.get("visual_prompt") or "").strip()
        if not prompt:
            raise StudioError(
                f"Scene '{scene['title']}' is missing a visual prompt.",
                code="MISSING_VISUAL_PROMPT",
                status_code=422,
            )

        ref_bytes: bytes | None = None
        ref_ids: list[str] = []
        if payload.reference_asset_id:
            ref_asset = await self._asset_repo.get_asset(payload.reference_asset_id)
            ref_path = self._resolve_disk_path(ref_asset["output_path"])
            if not ref_path.exists():
                raise StudioError(
                    f"Reference image '{payload.reference_asset_id}' is missing from storage.",
                    code="MISSING_REFERENCE_IMAGE",
                    status_code=422,
                )
            ref_bytes = ref_path.read_bytes()
            ref_ids = [payload.reference_asset_id]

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
        logger.info(
            "[Assets] Scene '%s': generating AI video clip (%s/%s, aspect=%s, %ss)...",
            scene["title"],
            provider,
            model,
            aspect,
            dur,
        )

        adapter = (
            self._video_factory(provider)
            if self._video_factory is not None
            else build_video_adapter(self._settings, provider)
        )
        res = await adapter.generate_video(
            prompt=prompt,
            aspect_ratio=aspect,
            duration_seconds=dur,
            model=model,
            reference_image_bytes=ref_bytes,
            timeout_seconds=self._settings.request_timeout_seconds,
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
