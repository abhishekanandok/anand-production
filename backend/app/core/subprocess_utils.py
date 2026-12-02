"""Cross-platform async subprocess execution safe on Windows SelectorEventLoop."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path

from app.core.exceptions import ProviderExecutionError


async def run_subprocess(
    args: list[str],
    *,
    timeout: int,
    timeout_code: str,
    timeout_label: str,
    cwd: Path | str | None = None,
) -> tuple[int, bytes, bytes]:
    """Run an executable in a worker thread without shell=True.

    Using ``subprocess.run`` inside ``asyncio.to_thread`` avoids Windows
    ``SelectorEventLoop`` ``NotImplementedError`` from ``asyncio.create_subprocess_exec``
    (common when running FastAPI with ``uvicorn --reload``).
    """

    def _exec() -> tuple[int, bytes, bytes]:
        completed = subprocess.run(
            args,
            cwd=str(cwd) if cwd is not None else None,
            capture_output=True,
            timeout=float(timeout),
            check=False,
        )
        return completed.returncode, completed.stdout or b"", completed.stderr or b""

    try:
        return await asyncio.to_thread(_exec)
    except subprocess.TimeoutExpired as exc:
        raise ProviderExecutionError(
            f"{timeout_label} timed out after {timeout}s.",
            code=timeout_code,
            status_code=504,
        ) from exc
