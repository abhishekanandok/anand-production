"""Phase 6 Blender 3D Scene Rendering and Character Reference service."""

from __future__ import annotations

import json
import logging
import uuid
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.artifacts import ProjectArtifactStore, write_json_atomic
from app.core.exceptions import ProviderExecutionError, StudioError
from app.core.storage import StorageService, sanitize_filename
from app.providers.blender.runner import (
    BLENDER_TEMPLATE_CATALOG,
    BlenderRunnerProtocol,
    SubprocessBlenderRunner,
    select_best_template,
)
from app.providers.image.adapters import build_image_adapter
from app.providers.resilience import gemini_chain, run_with_fallback
from app.repositories.asset_repo import AssetRepository
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.asset import AssetDetailResponse
from app.schemas.blender_3d import (
    CharacterReferenceRequest,
    Render3DSceneRequest,
    TemplateCatalogResponse,
    TemplateInfoResponse,
)
from app.schemas.character_dialogue import CharacterResponse
from app.schemas.common import ApprovalStatus, AssetType, ProductionStage, TaskType
from app.services.asset_service import compute_asset_cache_key

logger = logging.getLogger(__name__)

ALLOWED_3D_MODEL_EXTENSIONS = {".glb", ".gltf", ".blend", ".obj"}


class Blender3DService:
    """Renders Blender 3D templates and manages consistent character references."""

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
        blender_runner: BlenderRunnerProtocol | None = None,
        image_adapter_factory: Any = None,
        artifacts: ProjectArtifactStore | None = None,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._sb_repo = sb_repo
        self._cd_repo = cd_repo
        self._asset_repo = asset_repo
        self._runner = blender_runner or SubprocessBlenderRunner(settings)
        self._image_factory = image_adapter_factory
        self._artifacts = artifacts or ProjectArtifactStore(storage)

    def list_templates(self) -> TemplateCatalogResponse:
        probe = SubprocessBlenderRunner(self._settings)
        exe = probe.find_executable()
        templates = [
            TemplateInfoResponse(
                template_id=spec.template_id,
                name=spec.name,
                category=spec.category,
                description=spec.description,
                supported_aspect_ratios=list(spec.supported_aspect_ratios),
                default_parameters=dict(spec.default_parameters),
            )
            for spec in BLENDER_TEMPLATE_CATALOG.values()
        ]
        return TemplateCatalogResponse(
            blender_installed=exe is not None,
            blender_executable=exe,
            templates=templates,
        )

    def _resolve_disk_path(self, output_path: str) -> Path:
        p = Path(output_path)
        return p if p.is_absolute() else (self._storage.root.parent / p)

    async def render_scene_3d(
        self, scene_id: str, payload: Render3DSceneRequest
    ) -> AssetDetailResponse:
        scene = await self._sb_repo.get_scene(scene_id)
        project_id = scene["project_id"]
        await self._project_repo.get_project(project_id)

        scene_tpl = scene.get("blender_template")
        if not payload.template_id and scene_tpl and scene_tpl not in BLENDER_TEMPLATE_CATALOG:
            logger.warning(
                "[Blender3D] Scene %s has unknown AI template '%s'; auto-selecting best valid match.",
                scene_id[:8],
                scene_tpl,
            )
            scene_tpl = None

        template = select_best_template(
            explicit_template=payload.template_id or scene_tpl,
            visual_type=scene.get("visual_type", "blender_3d"),
            description=scene.get("visual_description", ""),
            environment=scene.get("environment", ""),
        )

        aspect = payload.aspect_ratio or scene.get("aspect_ratio") or "16:9"
        if aspect not in template.supported_aspect_ratios:
            raise StudioError(
                f"Template '{template.template_id}' does not support aspect ratio '{aspect}'.",
                code="UNSUPPORTED_SCENE_PARAMETERS",
                status_code=422,
            )

        duration = payload.duration_seconds or int(scene.get("duration_seconds") or 6)
        params: dict[str, Any] = {
            **template.default_parameters,
            **payload.extra_parameters,
            "duration_seconds": duration,
            "aspect_ratio": aspect,
            "camera_movement": payload.camera_movement or scene.get("camera_movement") or "Orbit",
        }
        if payload.camera_distance is not None:
            params["camera_distance"] = payload.camera_distance
        if payload.lighting_intensity is not None:
            params["lighting_intensity"] = payload.lighting_intensity

        # Validate numeric parameter sanity
        if float(params.get("camera_distance", 10.0)) <= 0:
            raise StudioError(
                "camera_distance must be positive.",
                code="UNSUPPORTED_SCENE_PARAMETERS",
                status_code=422,
            )

        cache_key = compute_asset_cache_key(
            provider="blender",
            model=template.template_id,
            asset_type=AssetType.BLENDER_RENDER.value,
            prompt=json.dumps(params, sort_keys=True),
            aspect_ratio=aspect,
            duration_seconds=duration,
        )

        if not payload.force_regenerate:
            cached = await self._asset_repo.find_cached_asset(
                project_id=project_id, cache_key=cache_key
            )
            if cached and self._resolve_disk_path(cached["output_path"]).exists():
                fname = Path(cached["output_path"]).name
                return AssetDetailResponse(
                    **cached,
                    cache_hit=True,
                    file_url=f"/api/v1/assets/files/{project_id}/{fname}",
                )

        self._storage.ensure_project_dir(project_id)
        fname = sanitize_filename(
            f"blender_{template.template_id}_{scene_id}_{uuid.uuid4().hex[:8]}.mp4"
        )
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", fname
        )

        await self._runner.render_template(
            template=template,
            params=params,
            output_path=out_path,
            timeout_seconds=max(300, self._settings.request_timeout_seconds),
        )
        if not out_path.exists() or out_path.stat().st_size == 0:
            raise ProviderExecutionError(
                f"Blender template '{template.template_id}' finished without a non-empty MP4 output.",
                code="BLENDER_RENDER_FAILED",
                status_code=502,
            )

        char_ref_ids: list[str] = []
        scene_char_keys = {
            str(c).strip().lower() for c in (scene.get("characters") or []) if str(c).strip()
        }
        if scene_char_keys:
            chars = await self._cd_repo.list_project_characters(project_id)
            matched_refs = {
                str(ch.get("visual_reference"))
                for ch in chars
                if ch.get("visual_reference")
                and (
                    str(ch.get("speaker_key") or "").lower() in scene_char_keys
                    or str(ch.get("name") or "").lower() in scene_char_keys
                )
            }
            if matched_refs:
                proj_assets = await self._asset_repo.list_project_assets(project_id)
                char_ref_ids = [
                    a["id"]
                    for a in proj_assets
                    if a.get("asset_type") == AssetType.CHARACTER_REFERENCE.value
                    and any(Path(a["output_path"]).name in ref for ref in matched_refs)
                ]

        logger.info(
            "[Blender 3D] Rendered template=%s for scene='%s' -> %s",
            template.template_id,
            scene.get("title", scene_id),
            out_path.name,
        )

        rel_path = str(out_path.relative_to(self._storage.root.parent))
        w, h = (
            (1080, 1920)
            if aspect == "9:16"
            else ((1080, 1080) if aspect == "1:1" else (1920, 1080))
        )
        doc = await self._asset_repo.create_asset(
            {
                "project_id": project_id,
                "scene_id": scene_id,
                "asset_type": AssetType.BLENDER_RENDER.value,
                "provider": "blender",
                "model": template.template_id,
                "prompt": f"Blender 3D template '{template.template_id}' ({aspect}, {duration}s)",
                "reference_asset_ids": char_ref_ids,
                "cache_key": cache_key,
                "output_path": rel_path,
                "mime_type": "video/mp4",
                "width": w,
                "height": h,
                "duration_seconds": float(duration),
                "status": "completed",
                "approval_status": ApprovalStatus.PENDING.value,
                "cost_usd": 0.0,
                "is_reusable": payload.is_reusable,
            }
        )
        await self._rs_repo.update_project_stage(project_id, ProductionStage.ASSETS.value)
        order_idx = int(scene.get("order_index") or 0) + 1
        write_json_atomic(
            self._artifacts.project_dir(project_id) / "scenes" / f"scene-{order_idx:03d}.json",
            scene,
        )
        self._artifacts.append_log(
            project_id,
            f"Blender 3D rendered template='{template.template_id}' for scene '{scene.get('title', scene_id)}'.",
        )
        return AssetDetailResponse(
            **doc,
            cache_hit=False,
            file_url=f"/api/v1/assets/files/{project_id}/{fname}",
        )

    async def generate_character_reference(
        self, character_id: str, payload: CharacterReferenceRequest
    ) -> AssetDetailResponse:
        char = await self._cd_repo.get_character(character_id)
        project_id = char.get("project_id") or "shared"
        if char.get("project_id"):
            await self._project_repo.get_project(project_id)

        prompt = (
            f"Character consistency reference sheet for {char['name']} ({char['role']}). "
            f"Gender: {char.get('gender_presentation', 'unspecified')}, Age: {char.get('age_range', 'Adult')}. "
            f"Appearance & outfit lock: {char.get('consistency_instructions') or char.get('description') or char['role']}. "
            f"{payload.style_notes or 'Clean neutral studio lighting, front and 3/4 view, consistent clothing and face.'}"
        )

        provider = self._settings.image_provider or "mock"
        model = self._settings.image_model or "mock-image-v1"
        cache_key = compute_asset_cache_key(
            provider=provider,
            model=model,
            asset_type=AssetType.CHARACTER_REFERENCE.value,
            prompt=prompt,
            aspect_ratio=payload.aspect_ratio,
        )

        if not payload.force_regenerate:
            cached = await self._asset_repo.find_cached_asset(
                project_id=project_id, cache_key=cache_key
            )
            if cached and self._resolve_disk_path(cached["output_path"]).exists():
                fname = Path(cached["output_path"]).name
                return AssetDetailResponse(
                    **cached,
                    cache_hit=True,
                    file_url=f"/api/v1/assets/files/{project_id}/{fname}",
                )

        adapter = (
            self._image_factory(provider)
            if self._image_factory is not None
            else build_image_adapter(self._settings, provider)
        )
        res, _used = await run_with_fallback(
            gemini_chain(provider, model, self._settings.image_fallback_models),
            lambda m: adapter.generate_image(
                prompt=prompt,
                aspect_ratio=payload.aspect_ratio,
                model=m,
                timeout_seconds=self._settings.request_timeout_seconds,
            ),
            label="character reference",
        )

        self._storage.ensure_project_dir(project_id)
        fname = sanitize_filename(
            f"charref_{character_id}_{uuid.uuid4().hex[:8]}.{res.file_extension}"
        )
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", fname
        )
        out_path.write_bytes(res.image_bytes)
        rel_path = str(out_path.relative_to(self._storage.root.parent))
        file_url = f"/api/v1/assets/files/{project_id}/{fname}"

        doc = await self._asset_repo.create_asset(
            {
                "project_id": project_id,
                "scene_id": None,
                "asset_type": AssetType.CHARACTER_REFERENCE.value,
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
                "approval_status": ApprovalStatus.APPROVED.value,
                "cost_usd": res.estimated_cost_usd,
                "is_reusable": True,
            }
        )
        await self._cd_repo.update_character(character_id, {"visual_reference": file_url})
        if char.get("project_id"):
            await self._rs_repo.record_cost_and_stage(
                project_id=project_id,
                provider=res.provider,
                model=res.model,
                task_type=TaskType.IMAGE.value,
                input_units=1,
                output_units=1,
                estimated_cost_usd=res.estimated_cost_usd,
            )
        return AssetDetailResponse(**doc, cache_hit=False, file_url=file_url)

    async def attach_character_3d_model(
        self, *, character_id: str, filename: str, content: bytes
    ) -> CharacterResponse:
        char = await self._cd_repo.get_character(character_id)
        if not content:
            raise StudioError(
                "Uploaded 3D model file is empty.", code="CORRUPT_UPLOAD", status_code=422
            )
        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_3D_MODEL_EXTENSIONS:
            raise StudioError(
                f"Unsupported 3D model format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_3D_MODEL_EXTENSIONS))}.",
                code="UNSUPPORTED_3D_MODEL_FORMAT",
                status_code=422,
            )

        project_id = char.get("project_id") or "shared"
        self._storage.ensure_project_dir(project_id)
        safe_name = sanitize_filename(f"model3d_{character_id}_{uuid.uuid4().hex[:6]}{ext}")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", safe_name
        )
        out_path.write_bytes(content)
        rel_path = str(out_path.relative_to(self._storage.root.parent))

        updated = await self._cd_repo.update_character(
            character_id,
            {"visual_reference": rel_path},
        )
        return CharacterResponse(**updated)
