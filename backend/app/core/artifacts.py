"""Atomic filesystem artifact persistence for per-project pipeline state and inspection."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from app.core.exceptions import NotFoundError, StorageSecurityError
from app.core.storage import StorageService, sanitize_filename
from app.schemas.common import utc_now

TOP_LEVEL_ARTIFACTS: tuple[str, ...] = (
    "job.json",
    "research.json",
    "plan.json",
    "script.json",
    "voice.json",
    "storyboard.json",
    "feedback.jsonl",
    "status.json",
    "cost.json",
    "run.log",
)


def write_text_atomic(path: Path, content: str) -> None:
    """Write UTF-8 text atomically via temp file + os.replace inside target directory."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", suffix=".part", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def write_json_atomic(path: Path, payload: Any) -> None:
    """Serialize human-readable JSON atomically to disk."""
    write_text_atomic(path, json.dumps(payload, indent=2, default=str, ensure_ascii=False) + "\n")


def read_json_safe(path: Path, default: Any = None) -> Any:
    """Read JSON from disk if present, returning default cleanly when missing."""
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def append_jsonl(path: Path, entry: dict[str, Any]) -> None:
    """Append a structured JSON line cleanly to a .jsonl artifact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(entry, default=str, ensure_ascii=False) + "\n"
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line)
        fh.flush()


class ProjectArtifactStore:
    """Manages stage artifacts, feedback logs, cost snapshots, and status files per project."""

    def __init__(self, storage: StorageService) -> None:
        self._storage = storage

    def project_dir(self, project_id: str) -> Path:
        return self._storage.ensure_project_dir(project_id)

    def artifact_path(self, project_id: str, relative_name: str) -> Path:
        parts = [p for p in Path(relative_name).parts if p not in ("", ".")]
        if not parts or any(p == ".." for p in parts):
            raise StorageSecurityError(f"Unsafe artifact name: {relative_name!r}")
        safe_id = sanitize_filename(project_id)
        return self._storage.resolve_within_root("projects", safe_id, *parts)

    def append_log(self, project_id: str, message: str) -> None:
        log_path = self.artifact_path(project_id, "run.log")
        ts = utc_now().strftime("%Y-%m-%d %H:%M:%SZ")
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(f"[{ts}] {message}\n")

    def init_project_artifacts(
        self,
        *,
        project_doc: dict[str, Any],
        stages_order: tuple[str, ...],
    ) -> dict[str, Any]:
        pid = project_doc["id"]
        now = utc_now().isoformat()
        self.project_dir(pid)

        job_doc = {
            "project_id": pid,
            "title": project_doc.get("title"),
            "topic": project_doc.get("topic"),
            "production_mode": project_doc.get("production_mode", "documentary"),
            "language": project_doc.get("language", "Hinglish"),
            "target_duration_seconds": project_doc.get("target_duration_seconds", 600),
            "target_audience": project_doc.get("target_audience", ""),
            "tone": project_doc.get("tone", ""),
            "visual_style": project_doc.get("visual_style", ""),
            "output_format": project_doc.get("output_format", "YouTube 16:9"),
            "reference_urls": project_doc.get("reference_urls", []),
            "additional_instructions": project_doc.get("additional_instructions", ""),
            "created_at": project_doc.get("created_at", now),
            "updated_at": now,
        }
        write_json_atomic(self.artifact_path(pid, "job.json"), job_doc)

        status_path = self.artifact_path(pid, "status.json")
        if not status_path.exists():
            status_doc: dict[str, Any] = {
                "project_id": pid,
                "production_mode": project_doc.get("production_mode", "documentary"),
                "overall_status": "draft",
                "current_stage": stages_order[0],
                "last_completed_stage": None,
                "failed_stage": None,
                "retry_count": 0,
                "stages": {
                    st: {
                        "stage": st,
                        "status": "pending",
                        "started_at": None,
                        "completed_at": None,
                        "retry_count": 0,
                        "error_message": None,
                        "artifact_path": None,
                    }
                    for st in stages_order
                },
                "updated_at": now,
            }
            write_json_atomic(status_path, status_doc)
        else:
            status_doc = read_json_safe(status_path, {})

        cost_path = self.artifact_path(pid, "cost.json")
        if not cost_path.exists():
            write_json_atomic(
                cost_path,
                {
                    "project_id": pid,
                    "max_budget_usd": project_doc.get("max_budget_usd"),
                    "estimated_total_usd": 0.0,
                    "actual_total_usd": 0.0,
                    "by_provider": {},
                    "by_model": {},
                    "records": [],
                    "updated_at": now,
                },
            )

        fb_path = self.artifact_path(pid, "feedback.jsonl")
        if not fb_path.exists():
            write_text_atomic(fb_path, "")

        self.append_log(
            pid,
            f"Initialized project workspace (mode={project_doc.get('production_mode', 'documentary')}, topic={project_doc.get('topic', '')!r}).",
        )
        return status_doc

    def load_status(self, project_id: str) -> dict[str, Any] | None:
        return read_json_safe(self.artifact_path(project_id, "status.json"))

    def save_status(self, project_id: str, status_doc: dict[str, Any]) -> None:
        status_doc["updated_at"] = utc_now().isoformat()
        write_json_atomic(self.artifact_path(project_id, "status.json"), status_doc)

    def write_stage_artifact(self, project_id: str, name: str, data: Any) -> Path:
        path = self.artifact_path(project_id, name)
        write_json_atomic(path, data)
        return path

    def sync_cost(
        self,
        *,
        project_id: str,
        max_budget_usd: float | None,
        estimated_total_usd: float,
        actual_total_usd: float,
        by_provider: dict[str, float],
        by_model: dict[str, float],
        records: list[dict[str, Any]],
    ) -> None:
        write_json_atomic(
            self.artifact_path(project_id, "cost.json"),
            {
                "project_id": project_id,
                "max_budget_usd": max_budget_usd,
                "estimated_total_usd": estimated_total_usd,
                "actual_total_usd": actual_total_usd,
                "by_provider": by_provider,
                "by_model": by_model,
                "records": records,
                "updated_at": utc_now().isoformat(),
            },
        )

    def record_feedback(self, project_id: str, entry: dict[str, Any]) -> dict[str, Any]:
        payload = {"created_at": utc_now().isoformat(), **entry}
        append_jsonl(self.artifact_path(project_id, "feedback.jsonl"), payload)
        self.append_log(
            project_id,
            f"Feedback recorded (target={entry.get('target_type', 'project')}:{entry.get('target_id', project_id)}).",
        )
        return payload

    def list_artifacts(self, project_id: str) -> list[dict[str, Any]]:
        pdir = self.project_dir(project_id)
        found: list[dict[str, Any]] = []
        for name in TOP_LEVEL_ARTIFACTS:
            p = pdir / name
            if p.exists() and p.is_file():
                stat = p.stat()
                found.append(
                    {
                        "name": name,
                        "size_bytes": stat.st_size,
                        "updated_at": stat.st_mtime,
                        "exists": True,
                    }
                )
        scenes_dir = pdir / "scenes"
        if scenes_dir.exists():
            for sp in sorted(scenes_dir.glob("*.json")):
                stat = sp.stat()
                found.append(
                    {
                        "name": f"scenes/{sp.name}",
                        "size_bytes": stat.st_size,
                        "updated_at": stat.st_mtime,
                        "exists": True,
                    }
                )
        return found

    def read_artifact_text(self, project_id: str, artifact_name: str) -> tuple[str, str]:
        p = self.artifact_path(project_id, artifact_name)
        if not p.exists() or not p.is_file():
            raise NotFoundError("Artifact", artifact_name)
        content_type = (
            "application/json"
            if p.suffix == ".json"
            else ("application/x-ndjson" if p.suffix == ".jsonl" else "text/plain")
        )
        return p.read_text(encoding="utf-8", errors="replace"), content_type
