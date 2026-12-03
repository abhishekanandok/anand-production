"""Safe local filesystem storage helpers restricted to STORAGE_ROOT."""

import re
import shutil
from pathlib import Path

from app.core.exceptions import StorageSecurityError

_SAFE_SEGMENT_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(name: str) -> str:
    """Sanitize a filename or path segment to prevent traversal and unsafe characters."""
    cleaned = _SAFE_SEGMENT_RE.sub("_", name.strip()).strip("._")
    if not cleaned or cleaned in {".", ".."}:
        raise StorageSecurityError("Invalid or empty filename.")
    return cleaned


class StorageService:
    """Manages project and export directories inside STORAGE_ROOT."""

    def __init__(self, storage_root: Path) -> None:
        self.root = storage_root.resolve()
        self.projects_root = self.root / "projects"
        self.exports_root = self.root / "exports"

    def ensure_base_dirs(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.projects_root.mkdir(parents=True, exist_ok=True)
        self.exports_root.mkdir(parents=True, exist_ok=True)

    def resolve_within_root(self, *parts: str) -> Path:
        """Resolve a relative path strictly inside STORAGE_ROOT."""
        candidate = self.root
        for part in parts:
            if not part or ".." in Path(part).parts or Path(part).is_absolute():
                raise StorageSecurityError(f"Unsafe path segment: {part!r}")
            candidate = candidate / part
        resolved = candidate.resolve()
        if not resolved.is_relative_to(self.root):
            raise StorageSecurityError("Path escapes configured storage root.")
        return resolved

    def ensure_project_dir(self, project_id: str) -> Path:
        safe_id = sanitize_filename(project_id)
        project_dir = self.resolve_within_root("projects", safe_id)
        for sub in (
            "audio",
            "scenes",
            "assets",
            "assets/images",
            "assets/video",
            "assets/characters",
            "assets/references",
            "assets/music",
            "assets/sfx",
            "renders",
            "renders/preview",
            "renders/final",
            "logs",
        ):
            (project_dir / sub).mkdir(parents=True, exist_ok=True)
        return project_dir

    def delete_project_dir(self, project_id: str) -> None:
        safe_id = sanitize_filename(project_id)
        project_dir = self.resolve_within_root("projects", safe_id)
        if project_dir.exists() and project_dir.is_dir():
            shutil.rmtree(project_dir)

    def ensure_reference_dir(self, reference_id: str) -> Path:
        safe_id = sanitize_filename(reference_id)
        ref_dir = self.resolve_within_root("references", safe_id)
        for sub in ("source", "audio", "frames", "clips", "logs"):
            (ref_dir / sub).mkdir(parents=True, exist_ok=True)
        return ref_dir

    def delete_reference_dir(self, reference_id: str) -> None:
        safe_id = sanitize_filename(reference_id)
        ref_dir = self.resolve_within_root("references", safe_id)
        if ref_dir.exists() and ref_dir.is_dir():
            shutil.rmtree(ref_dir)
