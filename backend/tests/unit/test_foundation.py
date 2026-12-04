"""Unit tests for Phase 1 config, storage safety, and provider registry."""

from pathlib import Path

import pytest

from app.config import Settings
from app.core.exceptions import StorageSecurityError
from app.core.storage import StorageService, sanitize_filename
from app.providers.registry import ProviderRegistry
from app.schemas.common import TaskType


def test_storage_prevents_path_traversal(tmp_path: Path) -> None:
    storage = StorageService(tmp_path / "storage")
    storage.ensure_base_dirs()

    with pytest.raises(StorageSecurityError):
        storage.resolve_within_root("projects", "..", "etc", "passwd")

    with pytest.raises(StorageSecurityError):
        storage.resolve_within_root("/absolute/path")

    assert sanitize_filename("My Video 01!.mp4") == "My_Video_01_.mp4"


def test_provider_registry_validates_keys_and_capabilities(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        text_provider="mock",
        text_model="mock-model-v1",
        structure_provider="gemini",
        structure_model="gemini-3.8-flash",
        gemini_api_key=None,
        text_fallback_provider="gemini",
        text_fallback_model="gemini-3.5-flash-lite",
    )
    registry = ProviderRegistry(settings)

    text_status = registry.evaluate_task(TaskType.TEXT)
    assert text_status.is_valid is True
    assert text_status.status == "configured"
    assert text_status.fallback_provider == "gemini"
    assert text_status.fallback_ready is False  # GEMINI_API_KEY is missing

    structure_status = registry.evaluate_task(TaskType.STRUCTURE)
    assert structure_status.is_valid is False
    assert structure_status.api_key_configured is False
    assert structure_status.status == "missing_api_key"


def test_provider_registry_rejects_unsupported_capability_and_model(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        text_provider="google_tts",  # voice-only provider assigned to text task
        text_model="chirp3-hd",
        research_provider="gemini",
        research_model="gpt-4o-mini",  # another vendor's model name on gemini
        gemini_api_key="gem-key",
    )
    registry = ProviderRegistry(settings)

    text_status = registry.evaluate_task(TaskType.TEXT)
    assert text_status.is_valid is False
    assert text_status.status == "unsupported_capability"

    research_status = registry.evaluate_task(TaskType.RESEARCH)
    assert research_status.is_valid is False
    assert research_status.status == "unsupported_model"
