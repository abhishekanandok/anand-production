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
        text_provider="gemini",
        text_model="gemini-2.5-flash",
        structure_provider="openai",
        structure_model="gpt-4o-mini",
        gemini_api_key="test-gem-key",
        openai_api_key=None,
        text_fallback_provider="openai",
        text_fallback_model="gpt-4o-mini",
    )
    registry = ProviderRegistry(settings)

    text_status = registry.evaluate_task(TaskType.TEXT)
    assert text_status.is_valid is True
    assert text_status.api_key_configured is True
    assert text_status.status == "configured"
    assert text_status.fallback_provider == "openai"
    assert text_status.fallback_ready is False  # openai_api_key is missing

    structure_status = registry.evaluate_task(TaskType.STRUCTURE)
    assert structure_status.is_valid is False
    assert structure_status.api_key_configured is False
    assert structure_status.status == "missing_api_key"


def test_provider_registry_rejects_unsupported_capability_and_model(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        text_provider="elevenlabs",  # voice-only provider assigned to text task
        text_model="eleven_multilingual_v2",
        research_provider="gemini",
        research_model="gpt-4o-mini",  # mismatched model for gemini
        gemini_api_key="gem-key",
        elevenlabs_api_key="el-key",
    )
    registry = ProviderRegistry(settings)

    text_status = registry.evaluate_task(TaskType.TEXT)
    assert text_status.is_valid is False
    assert text_status.status == "unsupported_capability"

    research_status = registry.evaluate_task(TaskType.RESEARCH)
    assert research_status.is_valid is False
    assert research_status.status == "unsupported_model"
