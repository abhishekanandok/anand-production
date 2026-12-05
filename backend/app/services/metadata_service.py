"""Phase 10 YouTube Thumbnails, Metadata Generation, and Audit Log service."""

from __future__ import annotations

import logging
import uuid
from typing import Any

from app.config import Settings
from app.core.exceptions import BudgetExceededError, StudioError
from app.core.storage import StorageService, sanitize_filename
from app.providers.executor import ProviderExecutor
from app.providers.image.adapters import build_image_adapter
from app.providers.resilience import gemini_chain, run_with_fallback
from app.repositories.asset_repo import AssetRepository
from app.repositories.metadata_repo import MetadataRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.common import ApprovalStatus, AssetType, ProductionStage, TaskType
from app.schemas.metadata import (
    AIMetadataOutput,
    AuditLogListResponse,
    AuditLogResponse,
    MetadataGenerateRequest,
    MetadataUpdateRequest,
    PublishingMetadataResponse,
    ThumbnailGenerateRequest,
)
from app.services.project_context import context_block
from app.services.project_service import CostService

logger = logging.getLogger(__name__)


def _thumbnail_aspect(output_format: str) -> str:
    """YouTube thumbnails are 16:9; Shorts/Reels covers are vertical; square stays square."""
    if "9:16" in output_format:
        return "9:16"
    if "1:1" in output_format:
        return "1:1"
    return "16:9"


class MetadataService:
    """Generates YouTube metadata, 16:9 thumbnails, and maintains project audit logs."""

    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        project_repo: ProjectRepository,
        rs_repo: ResearchScriptRepository,
        asset_repo: AssetRepository,
        meta_repo: MetadataRepository,
        cost_service: CostService,
        executor: ProviderExecutor,
        image_adapter_factory: Any = None,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._asset_repo = asset_repo
        self._meta_repo = meta_repo
        self._cost_service = cost_service
        self._executor = executor
        self._image_factory = image_adapter_factory

    async def _check_budget(self, override_budget: bool) -> None:
        summary = await self._cost_service.get_global_summary()
        if (
            summary.cost_tracking_enabled
            and summary.budget_exceeded
            and summary.require_approval_before_expensive_generation
            and not override_budget
        ):
            raise BudgetExceededError(summary.current_month_actual_usd, summary.monthly_budget_usd)

    async def generate_metadata(
        self, project_id: str, payload: MetadataGenerateRequest
    ) -> PublishingMetadataResponse:
        project = await self._project_repo.get_project(project_id)
        await self._check_budget(payload.override_budget)
        logger.info(
            "[Metadata] Generating YouTube SEO metadata & thumbnail prompt for project=%s...",
            project_id,
        )

        script = await self._rs_repo.get_latest_script(project_id)
        research = await self._rs_repo.get_latest_research(project_id)
        source_titles = ", ".join(s["title"] for s in research[1][:4]) if research else "N/A"
        script_excerpt = script["full_text"][:2000] if script else project["topic"]

        system_prompt = (
            "Generate YouTube/Instagram publishing metadata and a thumbnail prompt. "
            "Title: under 70 characters, curiosity + the main keyword up front, honest (no "
            "misleading clickbait), in the video's language style. "
            "Description: the first two lines are a hook that works in search previews, then "
            "2-4 short paragraphs using the topic's keywords naturally, then a call to action; "
            "plain text, no markdown. Tags: 12-20 search phrases. Hashtags: 3-6, each starting "
            "with #. Thumbnail prompt: describe one striking frame featuring the video's own "
            "characters and art style mid-reaction, strong visual hierarchy, clear focal subject, "
            "high contrast; overlay text is 2-4 words and goes in thumbnail_overlay_text."
        )
        user_prompt = (
            f"Topic: {project['topic']}\n"
            f"Title: {project['title']}\n"
            f"Language: {project['language']}\n"
            f"Category: {project['category']}\n"
            f"Channel Identity: {payload.channel_identity}\n"
            f"Visual style: {project.get('visual_style', '')}\n"
            f"Creator brief: {str(project.get('additional_instructions') or '')[:800]}\n"
            f"{context_block(project)}\n"
            f"Research Sources: {source_titles}\n"
            f"Script Excerpt:\n{script_excerpt}"
        )

        result = await self._executor.execute_structured(
            task_type=TaskType.TEXT,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=AIMetadataOutput,
        )
        parsed = result.parsed_json or {}

        saved = await self._meta_repo.upsert_metadata(
            project_id,
            {
                **parsed,
                "thumbnail_asset_id": None,
                "thumbnail_url": None,
                "approval_status": "pending",
                "provider": result.provider,
                "model": result.model,
                "estimated_cost_usd": result.estimated_cost_usd,
            },
        )
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=result.provider,
            model=result.model,
            task_type=TaskType.TEXT.value,
            input_units=result.input_units,
            output_units=result.output_units,
            estimated_cost_usd=result.estimated_cost_usd,
            new_stage=ProductionStage.METADATA.value,
        )
        await self._meta_repo.record_audit(
            project_id=project_id,
            action="metadata_generated",
            details={"provider": result.provider, "model": result.model},
        )
        return PublishingMetadataResponse(**saved)

    async def get_metadata(self, project_id: str) -> PublishingMetadataResponse:
        await self._project_repo.get_project(project_id)
        doc = await self._meta_repo.get_metadata(project_id)
        return PublishingMetadataResponse(**doc)

    async def update_metadata(
        self, project_id: str, payload: MetadataUpdateRequest
    ) -> PublishingMetadataResponse:
        await self._project_repo.get_project(project_id)
        updates = payload.model_dump(exclude_unset=True, mode="json")
        if not updates:
            return await self.get_metadata(project_id)

        updated = await self._meta_repo.update_metadata(project_id, updates)
        if payload.approval_status == "approved":
            await self._rs_repo.update_project_stage(project_id, ProductionStage.COMPLETED.value)
            await self._meta_repo.record_audit(
                project_id=project_id,
                action="metadata_approved_for_publishing",
                details={"youtube_title": updated["youtube_title"]},
            )
        return PublishingMetadataResponse(**updated)

    async def generate_thumbnail(
        self, project_id: str, payload: ThumbnailGenerateRequest
    ) -> PublishingMetadataResponse:
        await self._project_repo.get_project(project_id)
        meta = await self._meta_repo.get_metadata(project_id)
        await self._check_budget(payload.override_budget)

        prompt = (payload.prompt_override or meta.get("thumbnail_prompt") or "").strip()
        if not prompt:
            raise StudioError(
                "Thumbnail prompt is empty.",
                code="MISSING_THUMBNAIL_PROMPT",
                status_code=422,
            )

        project = await self._project_repo.get_project(project_id)
        aspect = _thumbnail_aspect(str(project.get("output_format") or ""))
        overlay = str(meta.get("thumbnail_overlay_text") or "").strip()
        full_prompt = (
            f"{prompt}\n\nPlatform thumbnail/cover, {aspect} frame. "
            + (
                f'Render the overlay text "{overlay}" exactly once, very large, bold and '
                "perfectly legible, with a strong outline or contrasting panel. "
                if overlay
                else "No text unless the prompt asks for it. "
            )
            + "Expressive faces, one clear focal subject, bright high-contrast colour, "
            "uncluttered background, no watermarks, no logos, no borders."
        )
        refs = await self._cast_reference_images(project_id)

        provider = self._settings.image_provider or "mock"
        model = self._settings.image_model or "mock-image-v1"
        logger.info("[Metadata] Generating %s thumbnail via %s/%s...", aspect, provider, model)
        adapter = (
            self._image_factory(provider)
            if self._image_factory is not None
            else build_image_adapter(self._settings, provider)
        )
        res, _used = await run_with_fallback(
            gemini_chain(provider, model, self._settings.image_fallback_models),
            lambda m: adapter.generate_image(
                prompt=full_prompt,
                aspect_ratio=aspect,
                model=m,
                timeout_seconds=self._settings.request_timeout_seconds,
                reference_images=refs or None,
            ),
            label="thumbnail",
        )

        self._storage.ensure_project_dir(project_id)
        fname = sanitize_filename(f"thumbnail_{uuid.uuid4().hex[:8]}.{res.file_extension}")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", fname
        )
        out_path.write_bytes(res.image_bytes)
        rel_path = str(out_path.relative_to(self._storage.root.parent))
        file_url = f"/api/v1/assets/files/{project_id}/{fname}"

        asset_doc = await self._asset_repo.create_asset(
            {
                "project_id": project_id,
                "scene_id": None,
                "asset_type": AssetType.IMAGE.value,
                "provider": res.provider,
                "model": res.model,
                "prompt": prompt,
                "reference_asset_ids": [],
                "cache_key": None,
                "output_path": rel_path,
                "mime_type": res.mime_type,
                "width": res.width,
                "height": res.height,
                "duration_seconds": None,
                "status": "completed",
                "approval_status": ApprovalStatus.PENDING.value,
                "cost_usd": res.estimated_cost_usd,
                "is_reusable": False,
            }
        )
        updated = await self._meta_repo.update_metadata(
            project_id,
            {
                "thumbnail_asset_id": asset_doc["id"],
                "thumbnail_url": file_url,
            },
        )
        await self._project_repo.set_cover_url(project_id, file_url)
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=res.provider,
            model=res.model,
            task_type=TaskType.IMAGE.value,
            input_units=1,
            output_units=1,
            estimated_cost_usd=res.estimated_cost_usd,
        )
        await self._meta_repo.record_audit(
            project_id=project_id,
            action="thumbnail_generated",
            details={"provider": res.provider, "model": res.model, "asset_id": asset_doc["id"]},
        )
        return PublishingMetadataResponse(**updated)

    async def _cast_reference_images(self, project_id: str, limit: int = 3) -> list[bytes]:
        """Character reference sheets, so the thumbnail shows the video's actual cast."""
        out: list[bytes] = []
        try:
            for asset in await self._asset_repo.list_project_assets(project_id):
                if asset.get("asset_type") != AssetType.CHARACTER_REFERENCE.value:
                    continue
                path = self._storage.root.parent / asset["output_path"]
                if path.exists():
                    out.append(path.read_bytes())
                if len(out) >= limit:
                    break
        except Exception:  # references only improve consistency; never block a thumbnail
            logger.debug("thumbnail references unavailable", exc_info=True)
        return out

    async def list_audit_logs(self, project_id: str) -> AuditLogListResponse:
        await self._project_repo.get_project(project_id)
        docs = await self._meta_repo.list_audit_logs(project_id)
        items = [AuditLogResponse(**d) for d in docs]
        return AuditLogListResponse(items=items, total=len(items))
