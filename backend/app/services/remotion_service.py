"""Phase 4 Remotion motion-graphics spec generation, bounded TS repair, and rendering."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from pathlib import Path
from typing import Any

from app.config import Settings
from app.core.artifacts import ProjectArtifactStore, write_json_atomic
from app.core.exceptions import StudioError
from app.core.storage import StorageService, sanitize_filename
from app.providers.executor import ProviderExecutor
from app.providers.remotion.runner import RemotionRunnerProtocol, SubprocessRemotionRunner
from app.repositories.asset_repo import AssetRepository
from app.repositories.character_dialogue_repo import CharacterDialogueRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.repositories.storyboard_repo import StoryboardRepository
from app.repositories.studio_repo import ProjectRepository
from app.schemas.asset import AssetDetailResponse
from app.schemas.common import ApprovalStatus, AssetType, ProductionStage, TaskType
from app.schemas.remotion import (
    AIRemotionSpecOutput,
    RemotionRenderRequest,
    RemotionRenderResponse,
    RemotionTemplateType,
)
from app.services.asset_service import compute_asset_cache_key

logger = logging.getLogger(__name__)

_FORBIDDEN_TSX_PATTERNS = re.compile(
    r"\b(eval|Function|child_process|require|process)\b|\bfs\.",
    flags=re.IGNORECASE,
)

_VISUAL_TYPE_DEFAULT_TEMPLATE: dict[str, RemotionTemplateType] = {
    "remotion_motion_graphics": "kinetic_text",
    "infographic": "infographic",
    "map_animation": "map",
    "timeline_animation": "timeline",
    "data_visualization": "chart",
    "ui_demo": "ui_demo",
    "text_animation": "kinetic_text",
    "diagram": "diagram",
}


def _dimensions_for_aspect(aspect_ratio: str) -> tuple[int, int]:
    if aspect_ratio == "9:16":
        return 1080, 1920
    if aspect_ratio == "1:1":
        return 1080, 1080
    return 1920, 1080


class RemotionService:
    """Generates audio-synced Remotion specs, validates TS, and renders previews/MP4 clips."""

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
        executor: ProviderExecutor,
        artifacts: ProjectArtifactStore | None = None,
        remotion_runner: RemotionRunnerProtocol | None = None,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._project_repo = project_repo
        self._rs_repo = rs_repo
        self._sb_repo = sb_repo
        self._cd_repo = cd_repo
        self._asset_repo = asset_repo
        self._executor = executor
        self._artifacts = artifacts or ProjectArtifactStore(storage)
        self._runner = remotion_runner or SubprocessRemotionRunner(settings)

    def _resolve_disk_path(self, output_path: str) -> Path:
        p = Path(output_path)
        return p if p.is_absolute() else (self._storage.root.parent / p)

    def _to_asset_response(
        self, doc: dict[str, Any], *, cache_hit: bool = False
    ) -> AssetDetailResponse:
        filename = Path(doc["output_path"]).name
        file_url = f"/api/v1/assets/files/{doc['project_id']}/{filename}"
        return AssetDetailResponse(**doc, cache_hit=cache_hit, file_url=file_url)

    async def _collect_word_timings(
        self, project_id: str, scene: dict[str, Any]
    ) -> list[dict[str, Any]]:
        dialogues = await self._cd_repo.list_dialogues(project_id)
        if not dialogues:
            return []

        linked_ids = set(scene.get("dialogue_ids") or [])
        if linked_ids:
            matched = [d for d in dialogues if d.get("id") in linked_ids]
        else:
            sec_id = scene.get("section_id")
            matched = [d for d in dialogues if sec_id and d.get("section_id") == sec_id]

        raw_words: list[dict[str, Any]] = []
        for dlg in matched:
            for w in dlg.get("word_timings") or []:
                word = str(w.get("word") or "").strip()
                if word:
                    raw_words.append(
                        {
                            "word": word,
                            "start": float(w.get("start") or 0.0),
                            "end": float(w.get("end") or 0.0),
                        }
                    )

        if not raw_words:
            return []

        base_start = min(w["start"] for w in raw_words)
        return [
            {
                "word": w["word"],
                "start": round(max(0.0, w["start"] - base_start), 3),
                "end": round(max(0.05, w["end"] - base_start), 3),
            }
            for w in raw_words
        ]

    def _build_generated_tsx(
        self,
        *,
        scene_id: str,
        spec_dict: dict[str, Any],
        custom_tsx_body: str | None,
    ) -> tuple[Path, str]:
        generated_dir = (self._settings.remotion_path / "src" / "generated").resolve()
        generated_dir.mkdir(parents=True, exist_ok=True)
        safe_id = sanitize_filename(scene_id).replace("-", "_")
        tsx_path = (generated_dir / f"scene_{safe_id}.tsx").resolve()
        if not tsx_path.is_relative_to(generated_dir):
            raise StudioError(
                "Unsafe generated Remotion scene path.",
                code="UNSAFE_PATH",
                status_code=400,
            )

        body_expr = "<></>"
        if custom_tsx_body:
            stripped = custom_tsx_body.strip()
            if _FORBIDDEN_TSX_PATTERNS.search(stripped):
                raise StudioError(
                    "Generated Remotion TSX contained disallowed runtime calls.",
                    code="UNSAFE_REMOTION_CODE",
                    status_code=422,
                )
            body_expr = stripped

        tsx_source = (
            'import React from "react";\n'
            'import { AbsoluteFill } from "remotion";\n'
            'import type { RemotionSceneSpec } from "../schema";\n\n'
            f"export const generatedSceneSpec: RemotionSceneSpec = {json.dumps(spec_dict, indent=2)};\n\n"
            "export const GeneratedSceneOverlay: React.FC<{ spec: RemotionSceneSpec }> = ({\n"
            "  spec,\n"
            "}) => {\n"
            "  void spec;\n"
            "  return (\n"
            "    <AbsoluteFill style={{ pointerEvents: 'none' }}>\n"
            f"      {body_expr}\n"
            "    </AbsoluteFill>\n"
            "  );\n"
            "};\n"
        )
        return tsx_path, tsx_source

    def _build_spec_dict(
        self,
        *,
        scene: dict[str, Any],
        spec_out: AIRemotionSpecOutput,
        word_timings: list[dict[str, Any]],
        template_override: RemotionTemplateType | None,
        fps: int,
    ) -> dict[str, Any]:
        duration_sec = max(2, int(scene.get("duration_seconds") or 8))
        aspect = scene.get("aspect_ratio") or "16:9"
        width, height = _dimensions_for_aspect(aspect)
        default_tpl = _VISUAL_TYPE_DEFAULT_TEMPLATE.get(
            scene.get("visual_type", ""), spec_out.template_type
        )
        template_type = template_override or (
            spec_out.template_type
            if scene.get("visual_type") in {"remotion_motion_graphics", ""}
            else default_tpl
        )
        return {
            "sceneId": scene["id"],
            "templateType": template_type,
            "headline": spec_out.headline,
            "subheadline": spec_out.subheadline,
            "accentColor": spec_out.accent_color,
            "secondaryColor": spec_out.secondary_color,
            "backgroundColor": spec_out.background_color,
            "cameraMotion": scene.get("camera_movement") or spec_out.camera_motion,
            "items": [
                {
                    "label": item.label,
                    "value": item.value,
                    "detail": item.detail,
                    **(
                        {"numericValue": item.numeric_value}
                        if item.numeric_value is not None
                        else {}
                    ),
                }
                for item in spec_out.items
            ],
            "wordTimings": word_timings,
            "width": width,
            "height": height,
            "fps": fps,
            "durationInFrames": duration_sec * fps,
        }

    async def generate_scene_remotion(
        self,
        scene_id: str,
        payload: RemotionRenderRequest,
    ) -> RemotionRenderResponse:
        scene = await self._sb_repo.get_scene(scene_id)
        project_id = scene["project_id"]
        project = await self._project_repo.get_project(project_id)

        word_timings = await self._collect_word_timings(project_id, scene)
        aspect = scene.get("aspect_ratio") or "16:9"
        duration_sec = max(2, int(scene.get("duration_seconds") or 8))
        timing_sig = hashlib.sha256(
            json.dumps(word_timings, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()[:12]
        cache_prompt = "|".join(
            [
                scene_id,
                str(scene.get("title") or ""),
                str(scene.get("visual_prompt") or ""),
                str(scene.get("on_screen_text") or ""),
                str(payload.template_override or "auto"),
                f"words:{timing_sig}",
                f"fps:{payload.fps}",
                f"preview:{payload.preview_only}:{payload.frame if payload.preview_only else 0}",
            ]
        )
        asset_type = (
            AssetType.IMAGE.value if payload.preview_only else AssetType.MOTION_GRAPHICS.value
        )
        cache_key = compute_asset_cache_key(
            provider="remotion",
            model=payload.template_override or "remotion-spec-v1",
            asset_type=asset_type,
            prompt=cache_prompt,
            aspect_ratio=aspect,
            duration_seconds=None if payload.preview_only else duration_sec,
        )

        generated_dir = self._settings.remotion_path / "src" / "generated"
        safe_id = sanitize_filename(scene_id).replace("-", "_")
        default_tsx = generated_dir / f"scene_{safe_id}.tsx"

        if not payload.force_refresh:
            cached = await self._asset_repo.find_cached_asset(
                project_id=project_id, cache_key=cache_key
            )
            if (
                cached
                and self._resolve_disk_path(cached["output_path"]).exists()
                and scene.get("remotion_spec")
            ):
                logger.info(
                    "[Remotion] Scene '%s': cache HIT (%s).",
                    scene["title"],
                    "preview" if payload.preview_only else "video",
                )
                return RemotionRenderResponse(
                    scene_id=scene_id,
                    asset=self._to_asset_response(cached, cache_hit=True).model_dump(mode="json"),
                    spec=scene["remotion_spec"],
                    generated_tsx_path=str(default_tsx),
                    repair_attempts=0,
                    cached=True,
                    preview_only=payload.preview_only,
                )

        system_prompt = (
            "You are a senior motion graphics director creating deterministic Remotion scene specs. "
            "Select the best template_type (kinetic_text, diagram, chart, timeline, map, ui_demo, infographic), "
            "write crisp high-contrast headline/subheadline copy matching the scene's on_screen_text and narration, "
            "choose cohesive hex colors, and populate up to 6 structured visual items. "
            "Leave custom_tsx_body null unless explicitly needed; never emit eval, require, fs, or process calls."
        )
        user_prompt = json.dumps(
            {
                "project_title": project.get("title"),
                "production_mode": project.get("production_mode", "documentary"),
                "scene_title": scene.get("title"),
                "visual_type": scene.get("visual_type"),
                "visual_description": scene.get("visual_description"),
                "visual_prompt": scene.get("visual_prompt"),
                "on_screen_text": scene.get("on_screen_text", ""),
                "camera_movement": scene.get("camera_movement", "Slow push-in"),
                "template_override": payload.template_override,
                "word_count": len(word_timings),
                "spoken_text_preview": " ".join(w["word"] for w in word_timings[:40]),
            }
        )

        if not self._runner.find_executable():
            raise StudioError(
                "Remotion CLI is not installed in the remotion workspace.",
                code="REMOTION_NOT_INSTALLED",
                status_code=503,
                recovery_hint="Run 'cd remotion && npm install' to enable motion graphics rendering.",
            )
        logger.info(
            "[Remotion] Generating structured motion spec for scene '%s'...", scene["title"]
        )
        call_res = await self._executor.execute_structured(
            task_type=TaskType.STRUCTURE,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            response_schema=AIRemotionSpecOutput,
        )
        spec_out = AIRemotionSpecOutput.model_validate(call_res.parsed_json)
        await self._rs_repo.record_cost_and_stage(
            project_id=project_id,
            provider=call_res.provider,
            model=call_res.model,
            task_type=TaskType.STRUCTURE.value,
            input_units=call_res.input_units,
            output_units=call_res.output_units,
            estimated_cost_usd=call_res.estimated_cost_usd,
            new_stage=ProductionStage.ASSETS.value,
        )

        max_repairs = max(0, int(self._settings.remotion_max_repair_attempts))
        repair_attempts = 0
        spec_dict = self._build_spec_dict(
            scene=scene,
            spec_out=spec_out,
            word_timings=word_timings,
            template_override=payload.template_override,
            fps=payload.fps,
        )
        tsx_path, tsx_source = self._build_generated_tsx(
            scene_id=scene_id,
            spec_dict=spec_dict,
            custom_tsx_body=spec_out.custom_tsx_body,
        )
        tsx_path.write_text(tsx_source, encoding="utf-8")

        while True:
            ok, compiler_errors = await self._runner.typecheck()
            if ok:
                break
            if repair_attempts >= max_repairs:
                tsx_path.unlink(missing_ok=True)
                raise StudioError(
                    "Generated Remotion TypeScript module failed compilation after repair retries.",
                    code="REMOTION_COMPILE_FAILED",
                    status_code=422,
                    details={
                        "repair_attempts": repair_attempts,
                        "compiler_errors": compiler_errors,
                    },
                    recovery_hint="Simplify the scene prompt or pick an explicit template override.",
                )
            repair_attempts += 1
            logger.warning(
                "[Remotion] TS typecheck failed (repair attempt %d/%d): %s",
                repair_attempts,
                max_repairs,
                compiler_errors[:200],
            )
            repair_res = await self._executor.execute_structured(
                task_type=TaskType.STRUCTURE,
                system_prompt=(
                    "Fix the Remotion TypeScript error in the generated scene spec. "
                    "Set custom_tsx_body to null if unsure and ensure valid data fields."
                ),
                user_prompt=json.dumps(
                    {
                        "compiler_errors": compiler_errors,
                        "previous_spec": spec_out.model_dump(mode="json"),
                    }
                ),
                response_schema=AIRemotionSpecOutput,
            )
            spec_out = AIRemotionSpecOutput.model_validate(repair_res.parsed_json)
            spec_dict = self._build_spec_dict(
                scene=scene,
                spec_out=spec_out,
                word_timings=word_timings,
                template_override=payload.template_override,
                fps=payload.fps,
            )
            tsx_path, tsx_source = self._build_generated_tsx(
                scene_id=scene_id,
                spec_dict=spec_dict,
                custom_tsx_body=spec_out.custom_tsx_body,
            )
            tsx_path.write_text(tsx_source, encoding="utf-8")

        self._storage.ensure_project_dir(project_id)
        ext = "png" if payload.preview_only else "mp4"
        mime_type = "image/png" if payload.preview_only else "video/mp4"
        fname = sanitize_filename(f"scene_{scene_id}_remotion_{uuid.uuid4().hex[:8]}.{ext}")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", fname
        )
        props = {"spec": spec_dict}

        if payload.preview_only:
            await self._runner.render_still(
                props=props,
                output_path=out_path,
                frame=min(payload.frame, max(0, spec_dict["durationInFrames"] - 1)),
            )
        else:
            await self._runner.render_video(props=props, output_path=out_path)

        rel_path = str(out_path.relative_to(self._storage.root.parent))
        doc = await self._asset_repo.create_asset(
            {
                "project_id": project_id,
                "scene_id": scene_id,
                "asset_type": asset_type,
                "provider": "remotion",
                "model": spec_dict["templateType"],
                "prompt": f"{spec_dict['templateType']}: {spec_dict['headline']}",
                "reference_asset_ids": [],
                "cache_key": cache_key,
                "output_path": rel_path,
                "mime_type": mime_type,
                "width": spec_dict["width"],
                "height": spec_dict["height"],
                "duration_seconds": None if payload.preview_only else float(duration_sec),
                "status": "completed",
                "approval_status": ApprovalStatus.PENDING.value,
                "cost_usd": 0.0,
                "is_reusable": True,
            }
        )

        updated_scene = await self._sb_repo.update_scene(scene_id, {"remotion_spec": spec_dict})
        order_idx = int(updated_scene.get("order_index") or 0) + 1
        scene_artifact = (
            self._artifacts.project_dir(project_id) / "scenes" / f"scene-{order_idx:03d}.json"
        )
        write_json_atomic(scene_artifact, updated_scene)
        self._artifacts.append_log(
            project_id,
            f"Remotion {'preview frame' if payload.preview_only else 'motion clip'} rendered for scene '{scene['title']}' (template={spec_dict['templateType']}, repairs={repair_attempts}).",
        )

        return RemotionRenderResponse(
            scene_id=scene_id,
            asset=self._to_asset_response(doc, cache_hit=False).model_dump(mode="json"),
            spec=spec_dict,
            generated_tsx_path=str(tsx_path),
            repair_attempts=repair_attempts,
            cached=False,
            preview_only=payload.preview_only,
        )
