"""Safe Remotion CLI and TypeScript compiler runner."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Protocol

from app.config import Settings
from app.core.exceptions import ProviderExecutionError, StudioError
from app.core.subprocess_utils import run_subprocess


class RemotionRunnerProtocol(Protocol):
    """Protocol implemented by SubprocessRemotionRunner and test doubles."""

    def find_executable(self) -> str | None: ...

    async def typecheck(self, *, timeout_seconds: int = 60) -> tuple[bool, str]: ...

    async def render_still(
        self,
        *,
        props: dict[str, Any],
        output_path: Path,
        frame: int = 30,
        timeout_seconds: int = 120,
    ) -> Path: ...

    async def render_video(
        self,
        *,
        props: dict[str, Any],
        output_path: Path,
        timeout_seconds: int = 240,
    ) -> Path: ...


class SubprocessRemotionRunner:
    """Executes tsc and Remotion CLI inside the isolated remotion/ workspace."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def _bin_name(self, name: str) -> str:
        return f"{name}.cmd" if os.name == "nt" else name

    def find_executable(self) -> str | None:
        local = self._settings.remotion_path / "node_modules" / ".bin" / self._bin_name("remotion")
        if local.exists():
            return str(local)
        return shutil.which(self._bin_name("remotion")) or shutil.which("remotion")

    def find_tsc_executable(self) -> str | None:
        local = self._settings.remotion_path / "node_modules" / ".bin" / self._bin_name("tsc")
        if local.exists():
            return str(local)
        return shutil.which(self._bin_name("tsc")) or shutil.which("tsc")

    def _require_workspace_and_cli(self) -> tuple[Path, str]:
        remotion_dir = self._settings.remotion_path
        exe = self.find_executable()
        if not remotion_dir.exists() or not exe:
            raise StudioError(
                "Remotion CLI is not installed in the remotion workspace.",
                code="REMOTION_NOT_INSTALLED",
                status_code=503,
                recovery_hint=(
                    "Run 'cd remotion && npm install' to enable motion graphics rendering."
                ),
            )
        return remotion_dir, exe

    async def typecheck(self, *, timeout_seconds: int = 60) -> tuple[bool, str]:
        remotion_dir, _ = self._require_workspace_and_cli()
        tsc_exe = self.find_tsc_executable()
        if not tsc_exe:
            raise StudioError(
                "TypeScript compiler (tsc) is not available in the remotion workspace.",
                code="REMOTION_NOT_INSTALLED",
                status_code=503,
                recovery_hint="Run 'cd remotion && npm install'.",
            )
        returncode, stdout, stderr = await run_subprocess(
            [tsc_exe, "--noEmit"],
            cwd=remotion_dir,
            timeout=timeout_seconds,
            timeout_code="REMOTION_TYPECHECK_TIMEOUT",
            timeout_label="Remotion TypeScript check",
        )
        if returncode == 0:
            return True, ""
        output = (stderr or stdout or b"").decode("utf-8", errors="ignore").strip()
        return False, output[-1200:]

    async def render_still(
        self,
        *,
        props: dict[str, Any],
        output_path: Path,
        frame: int = 30,
        timeout_seconds: int = 120,
    ) -> Path:
        remotion_dir, exe = self._require_workspace_and_cli()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as tmp:
            json.dump(props, tmp)
            props_file = tmp.name
        try:
            returncode, stdout, stderr = await run_subprocess(
                [
                    exe,
                    "still",
                    "src/index.ts",
                    "SceneSpecComposition",
                    str(output_path.resolve()),
                    "--props",
                    props_file,
                    "--frame",
                    str(frame),
                ],
                cwd=remotion_dir,
                timeout=timeout_seconds,
                timeout_code="REMOTION_RENDER_TIMEOUT",
                timeout_label="Remotion still render",
            )
            if returncode != 0 or not output_path.exists():
                err_tail = (stderr or stdout or b"").decode("utf-8", errors="ignore")[-600:]
                raise ProviderExecutionError(
                    f"Remotion still render failed (exit {returncode}): {err_tail}",
                    code="REMOTION_RENDER_FAILED",
                    status_code=502,
                    recovery_hint="Check the Remotion scene spec or repair generated TSX.",
                )
            return output_path
        finally:
            Path(props_file).unlink(missing_ok=True)

    async def render_video(
        self,
        *,
        props: dict[str, Any],
        output_path: Path,
        timeout_seconds: int = 240,
    ) -> Path:
        remotion_dir, exe = self._require_workspace_and_cli()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as tmp:
            json.dump(props, tmp)
            props_file = tmp.name
        try:
            returncode, stdout, stderr = await run_subprocess(
                [
                    exe,
                    "render",
                    "src/index.ts",
                    "SceneSpecComposition",
                    str(output_path.resolve()),
                    "--props",
                    props_file,
                ],
                cwd=remotion_dir,
                timeout=timeout_seconds,
                timeout_code="REMOTION_RENDER_TIMEOUT",
                timeout_label="Remotion video render",
            )
            if returncode != 0 or not output_path.exists():
                err_tail = (stderr or stdout or b"").decode("utf-8", errors="ignore")[-600:]
                raise ProviderExecutionError(
                    f"Remotion render failed (exit {returncode}): {err_tail}",
                    code="REMOTION_RENDER_FAILED",
                    status_code=502,
                    recovery_hint="Check Remotion CLI output or switch scene to image/video.",
                )
            return output_path
        finally:
            Path(props_file).unlink(missing_ok=True)

    async def typecheck_file(self, entry: Path, *, timeout_seconds: int = 90) -> tuple[bool, str]:
        """Typecheck one generated entry (and the scene it imports) in isolation.

        Generated scenes live outside src/, so a broken one can never break the project build
        or another scene's render.
        """
        remotion_dir, _ = self._require_workspace_and_cli()
        tsc_exe = self.find_tsc_executable()
        if not tsc_exe:
            raise StudioError(
                "TypeScript compiler (tsc) is not available in the remotion workspace.",
                code="REMOTION_NOT_INSTALLED",
                status_code=503,
                recovery_hint="Run 'cd remotion && npm install'.",
            )
        returncode, stdout, stderr = await run_subprocess(
            [
                tsc_exe,
                "--noEmit",
                "--jsx",
                "react-jsx",
                "--module",
                "esnext",
                "--moduleResolution",
                "bundler",
                "--target",
                "es2022",
                "--strict",
                "--skipLibCheck",
                "--esModuleInterop",
                "--isolatedModules",
                str(entry.resolve()),
            ],
            cwd=remotion_dir,
            timeout=timeout_seconds,
            timeout_code="REMOTION_TYPECHECK_TIMEOUT",
            timeout_label="Generated scene type check",
        )
        if returncode == 0:
            return True, ""
        output = (stdout or stderr or b"").decode("utf-8", errors="ignore").strip()
        return False, output[-2000:]

    async def render_entry(
        self,
        entry: Path,
        *,
        composition_id: str,
        output_path: Path,
        timeout_seconds: int = 420,
    ) -> Path:
        """Render a composition from a specific entry file (used for generated scenes)."""
        remotion_dir, exe = self._require_workspace_and_cli()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        returncode, stdout, stderr = await run_subprocess(
            [
                exe,
                "render",
                str(entry.resolve()),
                composition_id,
                str(output_path.resolve()),
                "--log",
                "error",
            ],
            cwd=remotion_dir,
            timeout=timeout_seconds,
            timeout_code="REMOTION_RENDER_TIMEOUT",
            timeout_label="Generated scene render",
        )
        if returncode != 0 or not output_path.exists():
            err_tail = (stderr or stdout or b"").decode("utf-8", errors="ignore")[-800:]
            raise ProviderExecutionError(
                f"Generated scene render failed (exit {returncode}): {err_tail}",
                code="REMOTION_RENDER_FAILED",
                status_code=502,
            )
        return output_path


    async def render_entry_still(
        self,
        entry: Path,
        *,
        composition_id: str,
        output_path: Path,
        frame: int,
        timeout_seconds: int = 240,
    ) -> Path:
        """Render one frame of a generated scene (for the visual self-review loop)."""
        remotion_dir, exe = self._require_workspace_and_cli()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        returncode, stdout, stderr = await run_subprocess(
            [
                exe,
                "still",
                str(entry.resolve()),
                composition_id,
                str(output_path.resolve()),
                "--frame",
                str(frame),
                "--log",
                "error",
            ],
            cwd=remotion_dir,
            timeout=timeout_seconds,
            timeout_code="REMOTION_RENDER_TIMEOUT",
            timeout_label="Generated scene still",
        )
        if returncode != 0 or not output_path.exists():
            err_tail = (stderr or stdout or b"").decode("utf-8", errors="ignore")[-800:]
            raise ProviderExecutionError(
                f"Generated scene still failed (exit {returncode}): {err_tail}",
                code="REMOTION_RENDER_FAILED",
                status_code=502,
            )
        return output_path
