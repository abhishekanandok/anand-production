"""Safe Blender CLI runner and 3D template catalog."""

from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from app.config import Settings
from app.core.exceptions import ProviderExecutionError, StudioError


@dataclass(frozen=True)
class BlenderTemplateSpec:
    template_id: str
    name: str
    category: str
    description: str
    script_filename: str
    supported_aspect_ratios: tuple[str, ...]
    default_parameters: dict[str, Any]
    keywords: tuple[str, ...]


BLENDER_TEMPLATE_CATALOG: dict[str, BlenderTemplateSpec] = {
    "black_hole": BlenderTemplateSpec(
        template_id="black_hole",
        name="Black Hole & Accretion Disk",
        category="Space & Astrophysics",
        description="Relativistic event horizon sphere with rotating glowing accretion disk and starfield.",
        script_filename="black_hole.py",
        supported_aspect_ratios=("16:9", "9:16", "1:1"),
        default_parameters={
            "core_radius": 1.8,
            "disk_radius": 4.5,
            "camera_distance": 11.0,
            "camera_movement": "Orbit",
            "lighting_intensity": 6.0,
            "fps": 24,
        },
        keywords=("black hole", "event horizon", "accretion", "singularity", "gravity"),
    ),
    "space_environment": BlenderTemplateSpec(
        template_id="space_environment",
        name="Space Planet & Orbital Fly-Through",
        category="Space & Astronomy",
        description="3D planetary sphere with optional orbital rings and solar key lighting.",
        script_filename="space_environment.py",
        supported_aspect_ratios=("16:9", "9:16", "1:1"),
        default_parameters={
            "planet_radius": 2.5,
            "show_rings": True,
            "camera_distance": 10.0,
            "camera_movement": "Aerial fly-through",
            "lighting_intensity": 4.0,
            "fps": 24,
        },
        keywords=("space", "planet", "orbit", "galaxy", "solar", "mars", "universe"),
    ),
    "science_lab": BlenderTemplateSpec(
        template_id="science_lab",
        name="Science Laboratory & Observatory",
        category="Science & Tech",
        description="Futuristic dark science lab stage for explainers and holographic telemetry.",
        script_filename="science_lab.py",
        supported_aspect_ratios=("16:9", "9:16", "1:1"),
        default_parameters={
            "camera_distance": 9.0,
            "camera_movement": "Slow push-in",
            "lighting_intensity": 120.0,
            "fps": 24,
        },
        keywords=("lab", "laboratory", "observatory", "scientist", "technology", "hologram"),
    ),
    "historical_environment": BlenderTemplateSpec(
        template_id="historical_environment",
        name="Historical Architecture & Columns",
        category="History",
        description="Atmospheric monument columns with directional sunlight for historical storytelling.",
        script_filename="historical_environment.py",
        supported_aspect_ratios=("16:9", "9:16", "1:1"),
        default_parameters={
            "camera_distance": 12.0,
            "camera_movement": "Pan",
            "lighting_intensity": 3.5,
            "fps": 24,
        },
        keywords=("history", "ancient", "temple", "monument", "historical"),
    ),
    "abstract_data_viz": BlenderTemplateSpec(
        template_id="abstract_data_viz",
        name="3D Animated Data Visualization",
        category="Explainer",
        description="Animated 3D columns for statistics, timelines, and quantitative comparisons.",
        script_filename="abstract_data_viz.py",
        supported_aspect_ratios=("16:9", "9:16", "1:1"),
        default_parameters={
            "bar_count": 6,
            "camera_distance": 10.0,
            "camera_movement": "Slow push-in",
            "lighting_intensity": 150.0,
            "fps": 24,
        },
        keywords=("data", "chart", "graph", "statistics", "explainer", "numbers"),
    ),
    "character_stage": BlenderTemplateSpec(
        template_id="character_stage",
        name="3D Character Dialogue Stage",
        category="Characters",
        description="Controllable character stage supporting imported GLB/GLTF 3D models and multi-angle cameras.",
        script_filename="character_stage.py",
        supported_aspect_ratios=("16:9", "9:16", "1:1"),
        default_parameters={
            "camera_distance": 6.0,
            "camera_movement": "Over-the-shoulder",
            "lighting_intensity": 120.0,
            "fps": 24,
        },
        keywords=("character", "dialogue", "conversation", "interview", "speaker"),
    ),
}


def select_best_template(
    *, explicit_template: str | None, visual_type: str, description: str, environment: str
) -> BlenderTemplateSpec:
    """Resolve an explicit template or pick the best matching 3D template."""
    if explicit_template:
        spec = BLENDER_TEMPLATE_CATALOG.get(explicit_template)
        if spec is None:
            raise StudioError(
                f"3D template '{explicit_template}' does not exist.",
                code="INVALID_3D_TEMPLATE",
                status_code=422,
                recovery_hint=f"Available templates: {', '.join(sorted(BLENDER_TEMPLATE_CATALOG))}.",
            )
        return spec

    if visual_type == "character_animation":
        return BLENDER_TEMPLATE_CATALOG["character_stage"]

    haystack = f"{description} {environment}".lower()
    for spec in BLENDER_TEMPLATE_CATALOG.values():
        if any(kw in haystack for kw in spec.keywords):
            return spec
    return BLENDER_TEMPLATE_CATALOG["space_environment"]


class BlenderRunnerProtocol(Protocol):
    async def render_template(
        self,
        *,
        template: BlenderTemplateSpec,
        params: dict[str, Any],
        output_path: Path,
        timeout_seconds: int = 300,
    ) -> Path: ...


class SubprocessBlenderRunner:
    """Executes Blender CLI safely in background mode without shell interpolation."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def find_executable(self) -> str | None:
        cmd = (self._settings.blender_executable or "").strip() or "blender"
        return shutil.which(cmd)

    async def render_template(
        self,
        *,
        template: BlenderTemplateSpec,
        params: dict[str, Any],
        output_path: Path,
        timeout_seconds: int = 300,
    ) -> Path:
        exe = self.find_executable()
        if not exe:
            raise StudioError(
                "Blender is not installed or BLENDER_EXECUTABLE is not configured.",
                code="BLENDER_NOT_INSTALLED",
                status_code=503,
                recovery_hint=(
                    "Install Blender and set BLENDER_EXECUTABLE in .env, or generate an AI image/video fallback."
                ),
            )

        script_path = (
            self._settings.blender_assets_path / "templates" / template.script_filename
        ).resolve()
        if not script_path.exists():
            raise StudioError(
                f"Blender template script '{template.script_filename}' was not found.",
                code="INVALID_3D_TEMPLATE",
                status_code=404,
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        run_params = {**params, "output_path": str(output_path.resolve())}

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as tmp:
            json.dump(run_params, tmp)
            params_file = tmp.name

        try:
            proc = await asyncio.create_subprocess_exec(
                exe,
                "--background",
                "--python",
                str(script_path),
                "--",
                params_file,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_seconds)
            except TimeoutError as exc:
                proc.kill()
                raise ProviderExecutionError(
                    f"Blender render timed out after {timeout_seconds}s.",
                    code="BLENDER_TIMEOUT",
                    status_code=504,
                ) from exc

            if proc.returncode != 0 or not output_path.exists():
                err_tail = (stderr or stdout or b"").decode("utf-8", errors="ignore")[-400:]
                raise ProviderExecutionError(
                    f"Blender render failed (exit {proc.returncode}): {err_tail}",
                    code="BLENDER_RENDER_FAILED",
                    status_code=502,
                    recovery_hint="Check Blender template parameters or switch this scene to AI image/video.",
                )
            return output_path
        finally:
            Path(params_file).unlink(missing_ok=True)
