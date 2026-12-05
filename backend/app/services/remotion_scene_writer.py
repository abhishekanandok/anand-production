"""Code-animated motion-graphics shots: the AI writes a Remotion scene, guided by craft skills.

For text, data, maps, chat screens, countdowns and diagrams, code animation beats AI video
(exact words and numbers, crisp type, frame-accurate timing). For each such shot the LLM writes
one self-contained TSX module following the template's motion-design craft (vendored
SKILL.md files) plus the house rules below. The module is typechecked on its own, repaired
with the compiler errors if needed, rendered to MP4 and stored as the shot's clip.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import uuid
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.config import Settings
from app.core.exceptions import StudioError
from app.core.storage import StorageService, sanitize_filename
from app.providers.executor import ProviderExecutor
from app.repositories.asset_repo import AssetRepository
from app.repositories.research_script_repo import ResearchScriptRepository
from app.schemas.common import ApprovalStatus, AssetType, ProductionStage, TaskType
from app.services.style_context import ProjectStyle

logger = logging.getLogger(__name__)

SCENES_DIRNAME = "generated-scenes"
FPS = 30
_ALLOWED_IMPORT = re.compile(r'^\s*import\s[^;]*?from\s+["\'](react|remotion)["\'];?\s*$', re.M)
_ANY_IMPORT = re.compile(r"^\s*import\s", re.M)
_FORBIDDEN = re.compile(
    r"\b(eval|Function\(|require\(|process\.|fetch\(|XMLHttpRequest|localStorage|document\.|"
    r"window\.|Math\.random|Date\.now|new Date|setTimeout|setInterval|staticFile|<Img|<img|"
    r"<Audio|<Video|OffthreadVideo|import\()",
)

HOUSE_RULES = """\
REMOTION SCENE RULES (must follow exactly):
1. Output ONE TypeScript React module. Export exactly: `export const GeneratedScene: React.FC = () => { ... };`
2. Import ONLY from "react" and "remotion" (AbsoluteFill, useCurrentFrame, useVideoConfig,
   interpolate, spring, Easing, Sequence). No other packages, images, fonts, audio, video,
   network, Math.random, Date, timers or browser globals.
3. Every animated value is derived from useCurrentFrame(); interpolate() always passes
   { extrapolateLeft: "clamp", extrapolateRight: "clamp" }; spring() uses fps from useVideoConfig().
4. Design for the exact canvas given. Fill the whole frame with a designed background
   (gradient, shapes, subtle motion) - never a blank or plain black frame.
5. SCALE: the main element (chart, headline, map, phone, diagram) fills at least 60% of the
   frame width and is centred in the safe area - no small elements floating in empty space.
   Typography: system-ui / Inter-like sans, heavy weights; headline 8-14% of frame height;
   numbers on a chart at least 3.5% of frame height; nothing smaller than 3% of frame height;
   tight tracking on headlines; high contrast against a mid-tone or bright background
   (avoid near-black backgrounds unless the style asks for dark).
6. Keep everything inside the safe area (vertical 9:16: centre 83% width x 73% height;
   16:9: 90% x 90%).
7. DO NOT write subtitles or transcribe the narration. Show only short display copy
   (headline, key words, numbers, labels): at most ~8 words per text block.
8. Motion: purposeful ease-out entrances (springs or Easing.out), staggered 3-6 frames,
   anticipation and overshoot used sparingly; elements settle by the last 15% of the shot
   and hold still so the cut lands on a clean frame.
9. Use the style palette given. Numbers count up with Math.round on interpolated values.
10. TypeScript must compile under strict mode: type every prop and array explicitly.
11. NO dashboard/HUD chrome: no status pills, "LIVE"/"PHASE"/"PROTOCOL" labels, fake IDs,
    corner brackets, scanlines or decorative micro-text. Every element on screen must carry
    the message. A chart or phone UI is fine when the shot is about data or a chat.
"""


class AISceneCode(BaseModel):
    tsx: str = Field(min_length=40, description="The complete TSX module source.")
    design_notes: str = Field(default="", max_length=600)


def _dimensions(aspect: str) -> tuple[int, int]:
    if aspect == "9:16":
        return 1080, 1920
    if aspect == "1:1":
        return 1080, 1080
    return 1920, 1080


def validate_scene_source(tsx: str) -> str | None:
    """Return a problem description, or None when the module looks safe and well-formed."""
    imports = _ANY_IMPORT.findall(tsx)
    allowed = _ALLOWED_IMPORT.findall(tsx)
    if len(imports) != len(allowed):
        return "Only imports from 'react' and 'remotion' are allowed."
    bad = _FORBIDDEN.search(tsx)
    if bad:
        return f"Forbidden API used: {bad.group(0)}"
    if "export const GeneratedScene" not in tsx:
        return "The module must `export const GeneratedScene: React.FC`."
    return None


def _strip_fences(text: str) -> str:
    m = re.search(r"```(?:tsx|typescript|ts|jsx)?\s*\n(.*?)```", text, flags=re.S)
    return (m.group(1) if m else text).strip()


_VISUAL_REVIEWS = 1
_PASS_SCORE = 7


class AIFrameReview(BaseModel):
    score: int = Field(ge=0, le=10)
    problems: list[str] = Field(default_factory=list, max_length=6)


class RemotionSceneWriter:
    def __init__(
        self,
        *,
        settings: Settings,
        storage: StorageService,
        executor: ProviderExecutor,
        asset_repo: AssetRepository,
        rs_repo: ResearchScriptRepository,
        runner: Any,
    ) -> None:
        self._settings = settings
        self._storage = storage
        self._executor = executor
        self._asset_repo = asset_repo
        self._rs_repo = rs_repo
        self._runner = runner

    def available(self) -> bool:
        return bool(
            self._runner is not None
            and hasattr(self._runner, "render_entry")
            and self._runner.find_executable()
        )

    def _scenes_dir(self) -> Path:
        d = (self._settings.remotion_path / SCENES_DIRNAME).resolve()
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _prompt(
        self,
        scene: dict[str, Any],
        style: ProjectStyle,
        width: int,
        height: int,
        frames: int,
    ) -> tuple[str, str]:
        tpl = style.template
        craft = tpl.motion_graphics_craft() if tpl else ""
        palette = []
        for sk in style.skills:
            palette.extend(sk.get("lighting_rules") or [])
        spoken = " ".join(str(x.get("text") or "") for x in scene.get("spoken_lines") or [])
        system = (
            "You are a senior motion designer and Remotion engineer. You write one complete, "
            "compiling Remotion scene per request, applying professional motion-design craft.\n\n"
            + HOUSE_RULES
            + ("\n\nCRAFT GUIDE (apply what fits this shot):\n" + craft if craft else "")
        )
        user = json.dumps(
            {
                "canvas": {
                    "width": width,
                    "height": height,
                    "fps": FPS,
                    "durationInFrames": frames,
                },
                "shot_title": scene.get("title"),
                "what_the_shot_shows": scene.get("visual_description"),
                "on_screen_text_idea": scene.get("on_screen_text") or "",
                "narration_during_shot_for_context_only_do_not_display": spoken[:500],
                "motion_graphics_kinds_for_this_template": list(tpl.motion_graphics_kinds)
                if tpl
                else [],
                "template": tpl.name if tpl else "Motion graphics",
                "visual_style": style._first("visual_style") or "",
                "palette_and_light": palette[:3],
                "transition_in": scene.get("transition") or "cut",
            },
            ensure_ascii=False,
        )
        return system, user

    async def _visual_review(
        self, entry: Path, scene: dict[str, Any], frames: int, project_id: str
    ) -> tuple[int, list[str]] | None:
        """Render the settled frame and let a vision model grade it (deliver-and-verify)."""
        if not hasattr(self._runner, "render_entry_still"):
            return None
        still = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "logs", f"mgcheck_{uuid.uuid4().hex[:8]}.png"
        )
        try:
            await self._runner.render_entry_still(
                entry, composition_id="GeneratedScene", output_path=still, frame=int(frames * 0.88)
            )
            res = await self._executor.execute_multimodal_structured(
                system_prompt=(
                    "You are a strict motion-design art director reviewing the final settled "
                    "frame of one animated shot."
                ),
                user_prompt=(
                    f"Shot intent: {scene.get('visual_description')}\n"
                    f"Display copy: {scene.get('on_screen_text') or ''}\n"
                    "Score 0-10 for a professional social video. Deduct heavily for: main "
                    "element filling less than ~60% of the frame, large empty areas, text too "
                    "small to read on a phone, low contrast or murky near-black frames, cramped "
                    "or overlapping elements, anything cut off at the edges. List concrete fixes."
                ),
                response_schema=AIFrameReview,
                image_paths=[still],
            )
        except Exception as exc:  # reviewing is best-effort; never block the shot on it
            logger.info("[MotionGraphics] Visual review skipped: %s", exc)
            return None
        finally:
            still.unlink(missing_ok=True)
        data = res.parsed_json or {}
        return int(data.get("score") or 0), [str(p) for p in data.get("problems") or []]

    async def produce(
        self,
        scene: dict[str, Any],
        style: ProjectStyle,
        *,
        project_id: str,
        beat_frames: list[int] | None = None,
    ) -> dict[str, Any]:
        """Write, check, render and store one motion-graphics shot. Returns the asset doc."""
        if not self.available():
            raise StudioError(
                "Remotion is not installed; motion-graphics shots cannot be rendered.",
                code="REMOTION_NOT_INSTALLED",
                status_code=503,
                recovery_hint="Run 'cd remotion && npm install'.",
            )
        width, height = _dimensions(scene.get("aspect_ratio") or "16:9")
        seconds = float(scene.get("duration_seconds") or 4.0) + 0.6
        frames = max(30, math.ceil(seconds * FPS))
        system, user = self._prompt(scene, style, width, height, frames)
        if beat_frames:
            user = (
                f"{user}\n\nMUSIC BEATS in this shot (frame numbers): {beat_frames[:24]}. "
                "Land key entrances, pops and emphasis on these frames (beat-sync)."
            )
        cache_key = hashlib.sha256(f"remotion-scene:v4:{system}:{user}".encode()).hexdigest()
        cached = await self._asset_repo.find_cached_asset(
            project_id=project_id, cache_key=cache_key
        )
        if cached and (self._storage.root.parent / cached["output_path"]).exists():
            return cached

        safe_id = sanitize_filename(scene["id"]).replace("-", "_")
        scenes_dir = self._scenes_dir()
        module = scenes_dir / f"scene_{safe_id}.tsx"
        entry = scenes_dir / f"entry_{safe_id}.tsx"
        entry.write_text(
            'import React from "react";\n'
            'import { Composition, registerRoot } from "remotion";\n'
            f'import {{ GeneratedScene }} from "./scene_{safe_id}";\n\n'
            "const Root: React.FC = () => (\n"
            "  <Composition\n"
            '    id="GeneratedScene"\n'
            "    component={GeneratedScene}\n"
            f"    durationInFrames={{{frames}}}\n"
            f"    fps={{{FPS}}}\n"
            f"    width={{{width}}}\n"
            f"    height={{{height}}}\n"
            "  />\n"
            ");\n\n"
            "registerRoot(Root);\n",
            encoding="utf-8",
        )

        attempts = max(1, int(self._settings.remotion_max_repair_attempts) + 1) + _VISUAL_REVIEWS
        reviews_left = _VISUAL_REVIEWS
        feedback = ""
        last_error = ""
        result = None
        last_good_tsx: str | None = None  # compiled module, kept if a visual rewrite fails
        for attempt in range(attempts):
            prompt = (
                user
                if not feedback
                else (
                    f"{user}\n\nYOUR PREVIOUS MODULE NEEDS CHANGES. Return the full corrected module.\n"
                    f"Problems:\n{feedback}"
                )
            )
            result = await self._executor.execute_structured(
                task_type=TaskType.STRUCTURE,
                system_prompt=system,
                user_prompt=prompt,
                response_schema=AISceneCode,
            )
            tsx = _strip_fences(str((result.parsed_json or {}).get("tsx") or ""))
            problem = validate_scene_source(tsx)
            if problem is None:
                module.write_text(tsx + "\n", encoding="utf-8")
                ok, errors = await self._runner.typecheck_file(entry)
                if ok:
                    last_good_tsx = tsx
                    if reviews_left <= 0:
                        break
                    reviews_left -= 1
                    review = await self._visual_review(entry, scene, frames, project_id)
                    if review is None or review[0] >= _PASS_SCORE:
                        break
                    problem = f"VISUAL REVIEW scored {review[0]}/10: " + "; ".join(review[1])
                else:
                    problem = errors
            last_error = problem
            feedback = f"{problem}\n\nPrevious module:\n{tsx[:6000]}" if tsx else problem
            logger.info(
                "[MotionGraphics] Scene '%s' attempt %d rejected: %s",
                scene.get("title"),
                attempt + 1,
                problem[:300],
            )
        else:
            if last_good_tsx is None:
                module.unlink(missing_ok=True)
                entry.unlink(missing_ok=True)
                raise StudioError(
                    f"Motion-graphics scene did not compile after {attempts} attempts: "
                    f"{last_error[:300]}",
                    code="REMOTION_SCENE_INVALID",
                    status_code=502,
                )
        if last_good_tsx is not None:
            module.write_text(last_good_tsx + "\n", encoding="utf-8")

        self._storage.ensure_project_dir(project_id)
        fname = sanitize_filename(f"mg_{scene['id']}_{uuid.uuid4().hex[:8]}.mp4")
        out_path = self._storage.resolve_within_root(
            "projects", sanitize_filename(project_id), "assets", fname
        )
        await self._runner.render_entry(
            entry, composition_id="GeneratedScene", output_path=out_path
        )
        doc = await self._asset_repo.create_asset(
            {
                "project_id": project_id,
                "scene_id": scene["id"],
                "asset_type": AssetType.MOTION_GRAPHICS.value,
                "provider": "remotion",
                "model": result.model if result else "remotion",
                "prompt": f"Code-animated motion graphics: {scene.get('title')}",
                "reference_asset_ids": [],
                "cache_key": cache_key,
                "output_path": str(out_path.relative_to(self._storage.root.parent)),
                "mime_type": "video/mp4",
                "width": width,
                "height": height,
                "duration_seconds": frames / FPS,
                "status": "completed",
                "approval_status": ApprovalStatus.APPROVED.value,
                "cost_usd": result.estimated_cost_usd if result else 0.0,
                "is_reusable": False,
            }
        )
        if result is not None:
            await self._rs_repo.record_cost_and_stage(
                project_id=project_id,
                provider=result.provider,
                model=result.model,
                task_type=TaskType.STRUCTURE.value,
                input_units=result.input_units,
                output_units=result.output_units,
                estimated_cost_usd=result.estimated_cost_usd,
                new_stage=ProductionStage.ASSETS.value,
            )
        return doc
