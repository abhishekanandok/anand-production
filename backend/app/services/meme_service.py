"""Phase 7 Meme & Reaction Asset Library and Context-Aware Suggestion service."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.config import Settings
from app.core.exceptions import (
    BudgetExceededError,
    StudioError,
    WorkflowPreconditionError,
)
from app.core.storage import StorageService, sanitize_filename
from app.providers.executor import ProviderExecutor
from app.providers.image.adapters import make_deterministic_png
from app.repositories.meme_repo import MemeRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.common import TaskType
from app.schemas.meme import (
    AIMemeSuggestionsOutput,
    CreateOriginalMemeRequest,
    MemeAssetListResponse,
    MemeAssetResponse,
    MemeCategory,
    MemeLicenseType,
    MemePlacementApprovalRequest,
    MemePlacementListResponse,
    MemePlacementResponse,
    MemeSuggestRequest,
)
from app.services.project_service import CostService

ALLOWED_MEME_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".webm"}
_SENSITIVE_KEYWORDS = (
    "genocide",
    "massacre",
    "suicide",
    "terminal illness",
    "funeral",
    "memorial",
    "tragedy",
    "terrorist attack",
    "homicide",
)


def is_sensitive_context(text: str) -> bool:
    lower = text.lower()
    return any(kw in lower for kw in _SENSITIVE_KEYWORDS)


class MemeService:
    """Manages reusable licensed/original meme assets and scene-aware placement suggestions."""

    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        project_repo: ProjectRepository,
        rs_repo: ResearchScriptRepository,
        sb_repo: StoryboardRepository,
        meme_repo: MemeRepository,
        cost_service: CostService,
        executor: ProviderExecutor,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._sb_repo = sb_repo
        self._meme_repo = meme_repo
        self._cost_service = cost_service
        self._executor = executor

    def _to_asset_response(self, doc: dict) -> MemeAssetResponse:
        filename = Path(doc["file_path"]).name
        return MemeAssetResponse(
            **doc,
            file_url=f"/api/v1/memes/files/{filename}",
        )

    async def create_original_reaction(
        self, payload: CreateOriginalMemeRequest
    ) -> MemeAssetResponse:
        self._storage.ensure_base_dirs()
        memes_dir = self._storage.resolve_within_root("memes")
        memes_dir.mkdir(parents=True, exist_ok=True)

        w, h = (
            (320, 180)
            if payload.aspect_ratio == "16:9"
            else ((180, 320) if payload.aspect_ratio == "9:16" else (256, 256))
        )
        png = make_deterministic_png(w, h, f"{payload.reaction_preset.value}:{payload.name}")
        fname = sanitize_filename(
            f"original_{payload.reaction_preset.value}_{uuid.uuid4().hex[:8]}.png"
        )
        out_path = self._storage.resolve_within_root("memes", fname)
        out_path.write_bytes(png)
        rel_path = str(out_path.relative_to(self._storage.root.parent))

        doc = await self._meme_repo.create_meme_asset(
            {
                "name": payload.name.strip(),
                "category": payload.category.value,
                "file_path": rel_path,
                "mime_type": "image/png",
                "duration_seconds": payload.duration_seconds,
                "aspect_ratio": payload.aspect_ratio,
                "tags": payload.tags,
                "has_audio": False,
                "license_type": MemeLicenseType.ORIGINAL_ANIMATION.value,
                "source_info": "Original Studio Reaction Generator",
                "usage_restrictions": "None (original studio asset)",
                "is_original_animation": True,
                "reaction_preset": payload.reaction_preset.value,
            }
        )
        return self._to_asset_response(doc)

    async def upload_meme_asset(
        self,
        *,
        name: str,
        category: MemeCategory,
        duration_seconds: float,
        aspect_ratio: str,
        tags: list[str],
        has_audio: bool,
        license_type: MemeLicenseType,
        source_info: str,
        usage_restrictions: str,
        filename: str,
        content: bytes,
    ) -> MemeAssetResponse:
        if not source_info or not source_info.strip():
            raise StudioError(
                "Source or license metadata is required for uploaded meme assets.",
                code="MISSING_SOURCE_METADATA",
                status_code=422,
                recovery_hint="Provide source URL, creator credit, or ownership confirmation.",
            )
        if duration_seconds <= 0 or duration_seconds > 30.0:
            raise StudioError(
                "Meme duration must be between 0.1 and 30.0 seconds.",
                code="INVALID_MEME_DURATION",
                status_code=422,
            )
        if aspect_ratio not in {"16:9", "9:16", "1:1"}:
            raise StudioError(
                f"Invalid aspect ratio '{aspect_ratio}'.",
                code="UNSUPPORTED_ASPECT_RATIO",
                status_code=422,
            )
        if not content:
            raise StudioError(
                "Uploaded meme file is empty.", code="CORRUPT_UPLOAD", status_code=422
            )

        ext = Path(filename).suffix.lower()
        if ext not in ALLOWED_MEME_EXTENSIONS:
            raise StudioError(
                f"Unsupported meme format '{ext}'. Allowed: {', '.join(sorted(ALLOWED_MEME_EXTENSIONS))}.",
                code="UNSUPPORTED_FILE_FORMAT",
                status_code=422,
            )

        mime_map = {
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".webp": "image/webp",
            ".gif": "image/gif",
            ".mp4": "video/mp4",
            ".webm": "video/webm",
        }
        self._storage.ensure_base_dirs()
        memes_dir = self._storage.resolve_within_root("memes")
        memes_dir.mkdir(parents=True, exist_ok=True)
        fname = sanitize_filename(f"meme_{uuid.uuid4().hex[:8]}_{Path(filename).stem}{ext}")
        out_path = self._storage.resolve_within_root("memes", fname)
        out_path.write_bytes(content)
        rel_path = str(out_path.relative_to(self._storage.root.parent))

        doc = await self._meme_repo.create_meme_asset(
            {
                "name": name.strip(),
                "category": category.value,
                "file_path": rel_path,
                "mime_type": mime_map[ext],
                "duration_seconds": duration_seconds,
                "aspect_ratio": aspect_ratio,
                "tags": tags,
                "has_audio": has_audio,
                "license_type": license_type.value,
                "source_info": source_info.strip(),
                "usage_restrictions": usage_restrictions.strip()
                or "Verify attribution if applicable.",
                "is_original_animation": False,
                "reaction_preset": None,
            }
        )
        return self._to_asset_response(doc)

    async def list_meme_assets(
        self, category: str | None = None, tag: str | None = None
    ) -> MemeAssetListResponse:
        docs = await self._meme_repo.list_meme_assets(category=category)
        if tag:
            needle = tag.strip().lower()
            docs = [d for d in docs if any(needle in t.lower() for t in d.get("tags", []))]
        items = [self._to_asset_response(d) for d in docs]
        return MemeAssetListResponse(items=items, total=len(items))

    async def delete_meme_asset(self, meme_id: str) -> None:
        doc = await self._meme_repo.get_meme_asset(meme_id)
        p = Path(doc["file_path"])
        full = p if p.is_absolute() else (self._storage.root.parent / p)
        await self._meme_repo.delete_meme_asset(meme_id)
        if full.exists() and full.is_file() and full.resolve().is_relative_to(self._storage.root):
            full.unlink()

    async def suggest_memes_for_project(
        self, project_id: str, payload: MemeSuggestRequest
    ) -> MemePlacementListResponse:
        project = await self._project_repo.get_project(project_id)
        if not project.get("meme_usage_enabled", True) or (
            (project.get("humor_level") or "").lower() == "none"
        ):
            raise WorkflowPreconditionError(
                "Memes are disabled for this project.",
                code="MEMES_DISABLED",
                recovery_hint="Enable meme usage in project settings if you want humor suggestions.",
            )

        if is_sensitive_context(f"{project['topic']} {project['title']}"):
            raise WorkflowPreconditionError(
                "Topic appears serious or sensitive; comedic meme insertion was skipped by safety guardrails.",
                code="SENSITIVE_CONTENT_GUARDRAIL",
                recovery_hint="Review manually before adding any humor to sensitive topics.",
            )

        sb_pair = await self._sb_repo.get_latest_storyboard(project_id)
        if sb_pair is None or not sb_pair[1]:
            raise WorkflowPreconditionError(
                "Generate a storyboard before requesting scene-aware meme suggestions.",
                code="STORYBOARD_MISSING",
                recovery_hint="Create storyboard scenes in Phase 4 first.",
            )
        _, scenes = sb_pair

        summary = await self._cost_service.get_global_summary()
        if (
            summary.cost_tracking_enabled
            and summary.budget_exceeded
            and summary.require_approval_before_expensive_generation
            and not payload.override_budget
        ):
            raise BudgetExceededError(summary.current_month_actual_usd, summary.monthly_budget_usd)

        scenes_by_id = {s["id"]: s for s in scenes}
        safe_scenes = [
            s
            for s in scenes
            if not is_sensitive_context(f"{s.get('title', '')} {s.get('visual_description', '')}")
        ]
        if not safe_scenes:
            return MemePlacementListResponse(items=[], total=0)

        scene_lines = "\n".join(
            f"- scene_id={s['id']} | title='{s['title']}' | duration={s['duration_seconds']}s | desc={s['visual_description']}"
            for s in safe_scenes
        )
        system_prompt = (
            "Suggest up to the requested number of tasteful, context-aware humor/reaction "
            "moments (e.g. relatable Indian/Hinglish humor, dramatic zoom, witty caption). "
            "Do NOT insert memes into serious or sensitive moments. Return ONLY valid scene_ids from the list."
        )
        user_prompt = (
            f"Topic: {project['topic']}\n"
            f"Language: {project['language']}\n"
            f"Humor Level: {project['humor_level']}\n"
            f"Max Suggestions: {payload.max_suggestions}\n"
            f"Scenes:\n{scene_lines}"
        )

        result = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=AIMemeSuggestionsOutput,
        )
        parsed = result.parsed_json or {}
        library = await self._meme_repo.list_meme_assets()

        entries: list[dict] = []
        for item in (parsed.get("suggestions") or [])[: payload.max_suggestions]:
            sid = item.get("scene_id")
            if sid not in scenes_by_id:
                sid = safe_scenes[0]["id"]
            scene = scenes_by_id[sid]

            # Match a reusable library asset of matching category if available
            matched_asset = next(
                (m for m in library if m["category"] == item.get("category")),
                library[0] if library else None,
            )
            dur = min(float(item.get("duration_seconds", 2.5)), float(scene["duration_seconds"]))
            entries.append(
                {
                    "scene_id": sid,
                    "scene_title": scene["title"],
                    "meme_asset_id": matched_asset["id"] if matched_asset else None,
                    "meme_asset_name": matched_asset["name"] if matched_asset else None,
                    "category": item.get("category", MemeCategory.REACTION.value),
                    "reaction_preset": item.get("reaction_preset", "dramatic_zoom"),
                    "caption_text": item.get("caption_text", ""),
                    "rationale": item.get("rationale", ""),
                    "start_offset_seconds": float(item.get("start_offset_seconds", 1.0)),
                    "duration_seconds": max(0.5, dur),
                    "audio_sync_mode": item.get("audio_sync_mode", "sfx_overlay"),
                    "approval_status": "pending",
                }
            )

        saved = await self._meme_repo.save_placements(project_id, entries)
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=result.provider,
            model=result.model,
            task_type=TaskType.STRUCTURE.value,
            input_units=result.input_units,
            output_units=result.output_units,
            estimated_cost_usd=result.estimated_cost_usd,
        )
        return MemePlacementListResponse(
            items=[MemePlacementResponse(**d) for d in saved],
            total=len(saved),
        )

    async def list_project_placements(self, project_id: str) -> MemePlacementListResponse:
        await self._project_repo.get_project(project_id)
        docs = await self._meme_repo.list_placements(project_id)
        return MemePlacementListResponse(
            items=[MemePlacementResponse(**d) for d in docs],
            total=len(docs),
        )

    async def approve_placement(
        self, placement_id: str, payload: MemePlacementApprovalRequest
    ) -> MemePlacementResponse:
        await self._meme_repo.get_placement(placement_id)
        updates = payload.model_dump(exclude_unset=True, mode="json")
        if payload.meme_asset_id:
            asset = await self._meme_repo.get_meme_asset(payload.meme_asset_id)
            updates["meme_asset_name"] = asset["name"]
        updated = await self._meme_repo.update_placement(placement_id, updates)
        return MemePlacementResponse(**updated)

    async def delete_placement(self, placement_id: str) -> None:
        await self._meme_repo.delete_placement(placement_id)
