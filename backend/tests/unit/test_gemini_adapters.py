"""Unit tests for Gemini primary configuration, native image generation, and audio transcription."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from app.config import Settings
from app.providers.image.adapters import GeminiImageAdapter
from app.providers.registry import ProviderRegistry
from app.providers.transcription.adapters import (
    GeminiTranscriptionAdapter,
    build_transcription_adapter,
)
from app.schemas.common import TaskType


def test_registry_supports_gemini_native_image_and_transcription(tmp_path: Path) -> None:
    s = Settings(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        mongodb_uri="mongodb+srv://user:pass@example.mongodb.net/",
        default_ai_provider="gemini",
        text_provider="gemini",
        text_model="gemini-2.5-flash",
        research_provider="gemini",
        research_model="gemini-2.5-flash",
        structure_provider="gemini",
        structure_model="gemini-2.5-flash",
        image_provider="gemini",
        image_model="gemini-2.5-flash-image",
        video_provider="gemini",
        video_model="veo-2.0-generate-001",
        transcription_provider="gemini",
        transcription_model="gemini-2.5-flash",
        gemini_api_key="test-gemini-key",
    )
    reg = ProviderRegistry(s)
    for task in (
        TaskType.TEXT,
        TaskType.RESEARCH,
        TaskType.STRUCTURE,
        TaskType.IMAGE,
        TaskType.VIDEO,
        TaskType.TRANSCRIPTION,
    ):
        st = reg.evaluate_task(task)
        assert st.is_valid is True, st
        assert st.provider == "gemini"


async def test_gemini_image_adapter_uses_generate_content_for_gemini_models() -> None:
    adapter = GeminiImageAdapter("test-key")

    async def _fake_generate_content(**kwargs: Any) -> Any:
        assert kwargs["model"] == "gemini-2.5-flash-image"
        part = SimpleNamespace(
            inline_data=SimpleNamespace(mime_type="image/png", data=b"\x89PNG\r\n\x1a\nfake")
        )
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])

    adapter._client = SimpleNamespace(  # type: ignore[assignment]
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=_fake_generate_content))
    )
    res = await adapter.generate_image(
        prompt="Nebula starfield",
        aspect_ratio="16:9",
        model="gemini-2.5-flash-image",
    )
    assert res.provider == "gemini"
    assert res.mime_type == "image/png"
    assert res.image_bytes.startswith(b"\x89PNG")


async def test_gemini_image_adapter_uses_interactions_for_nano_banana() -> None:
    import base64

    adapter = GeminiImageAdapter("test-key")
    payload = base64.b64encode(b"\xff\xd8\xff\xe0fakejpeg").decode("ascii")

    async def _fake_interactions_create(**kwargs: Any) -> Any:
        assert kwargs["model"] == "gemini-nano-banana-2.1"
        assert "16:9" in kwargs["input"]
        return SimpleNamespace(
            output_image=SimpleNamespace(mime_type="image/jpeg", data=payload)
        )

    adapter._client = SimpleNamespace(  # type: ignore[assignment]
        aio=SimpleNamespace(
            interactions=SimpleNamespace(create=_fake_interactions_create)
        )
    )
    res = await adapter.generate_image(
        prompt="Swaasta healthcare ecosystem",
        aspect_ratio="16:9",
        model="gemini-nano-banana-2.1",
    )
    assert res.provider == "gemini"
    assert res.mime_type == "image/jpeg"
    assert res.file_extension == "jpg"
    assert res.image_bytes.startswith(b"\xff\xd8\xff")


async def test_gemini_transcription_adapter_extracts_word_timings(tmp_path: Path) -> None:
    audio_file = tmp_path / "clip.mp3"
    audio_file.write_bytes(b"ID3mock")

    s = Settings(
        _env_file=None,
        transcription_provider="gemini",
        transcription_model="gemini-2.5-flash",
        gemini_api_key="test-key",
    )
    adapter = build_transcription_adapter(s)
    assert isinstance(adapter, GeminiTranscriptionAdapter)

    async def _fake_generate_content(**kwargs: Any) -> Any:
        assert kwargs["model"] == "gemini-2.5-flash"
        return SimpleNamespace(
            text=json.dumps(
                {
                    "text": "Hello cosmos",
                    "duration": 1.6,
                    "words": [
                        {"word": "Hello", "start": 0.0, "end": 0.7},
                        {"word": "cosmos", "start": 0.75, "end": 1.6},
                    ],
                }
            )
        )

    adapter._client = SimpleNamespace(  # type: ignore[assignment]
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=_fake_generate_content))
    )
    res = await adapter.transcribe_with_words(audio_path=audio_file, model="gemini-2.5-flash")
    assert res.provider == "gemini"
    assert len(res.words) == 2
    assert res.words[1].word == "cosmos"
