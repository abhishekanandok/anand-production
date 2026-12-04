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
        assert kwargs["response_format"]["aspect_ratio"] == "16:9"
        assert kwargs["input"] == "Swaasta healthcare ecosystem"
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


async def test_gemini_voice_adapter_and_registry_tts() -> None:
    from app.providers.voice.base import VoiceSettings
    from app.providers.voice.factory import build_voice_adapter
    from app.providers.voice.gemini_tts_adapter import GeminiVoiceAdapter

    s = Settings(
        _env_file=None,
        voice_provider="gemini",
        voice_model="gemini-3.8-flash-tts",
        gemini_api_key="test-key",
    )
    reg = ProviderRegistry(s)
    st = reg.evaluate_task(TaskType.VOICE)
    assert st.is_valid is True
    assert st.provider == "gemini"

    adapter = build_voice_adapter(s, "gemini")
    assert isinstance(adapter, GeminiVoiceAdapter)

    async def _fake_generate_tts(**kwargs: Any) -> Any:
        assert kwargs["model"] == "gemini-3.8-flash-tts"
        part = SimpleNamespace(
            inline_data=SimpleNamespace(
                mime_type="audio/L16;codec=pcm;rate=24000",
                data=b"\x00\x00" * 12000,  # 0.5s mono 24kHz PCM16
            )
        )
        return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))])

    adapter._client = SimpleNamespace(  # type: ignore[assignment]
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=_fake_generate_tts))
    )
    res = await adapter.synthesize(
        text="Welcome to Swaasta.",
        voice_id="Aoede",
        language="English",
        emotion="warm",
        settings=VoiceSettings(),
        model="gemini-3.8-flash-tts",
    )
    assert res.provider == "gemini"
    assert res.file_extension == "wav"
    assert res.audio_bytes.startswith(b"RIFF")
    assert abs(res.duration_seconds - 0.5) < 0.05


async def test_gemini_adapter_search_uses_two_step_grounding_and_search_model() -> None:
    from pydantic import BaseModel

    from app.providers.gemini.adapter import GeminiAdapter

    class _MiniResearch(BaseModel):
        overview: str
        sources: list[dict[str, str]]

    adapter = GeminiAdapter("test-key")
    calls: list[dict[str, Any]] = []

    async def _fake_generate_content(**kwargs: Any) -> Any:
        calls.append(kwargs)
        if len(calls) == 1:
            return SimpleNamespace(
                text="Dr. Archibald patented tomato pills in 1834.",
                candidates=[
                    SimpleNamespace(
                        grounding_metadata=SimpleNamespace(
                            grounding_chunks=[
                                SimpleNamespace(
                                    web=SimpleNamespace(
                                        uri="https://example.com/ketchup-history",
                                        title="Ketchup History",
                                    )
                                )
                            ]
                        )
                    )
                ],
                usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=50),
            )
        return SimpleNamespace(
            text=json.dumps(
                {
                    "overview": "Tomato ketchup was sold as pills in the 1830s.",
                    "sources": [
                        {
                            "title": "Ketchup History",
                            "url": "https://example.com/ketchup-history",
                        }
                    ],
                }
            ),
            candidates=[],
            usage_metadata=SimpleNamespace(prompt_token_count=200, candidates_token_count=80),
        )

    adapter._client = SimpleNamespace(  # type: ignore[assignment]
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=_fake_generate_content))
    )

    res = await adapter.generate_structured(
        model="gemini-4-carbon",
        system_prompt="Research fact checker.",
        user_prompt="Research tomato ketchup medicine myth.",
        response_schema=_MiniResearch,
        enable_search=True,
    )

    assert len(calls) == 2
    assert calls[0]["model"] == "gemini-3.8-flash"
    assert calls[0]["config"].tools is not None
    assert calls[0]["config"].response_mime_type is None

    assert calls[1]["model"] == "gemini-3.8-flash"
    assert calls[1]["config"].tools is None
    assert calls[1]["config"].response_mime_type == "application/json"
    assert "https://example.com/ketchup-history" in calls[1]["contents"]

    assert res.model == "gemini-3.8-flash"
    assert res.parsed_json["overview"].startswith("Tomato ketchup")
    assert res.grounding_urls == [
        {"url": "https://example.com/ketchup-history", "title": "Ketchup History"}
    ]
    assert res.input_units == 300
    assert res.output_units == 130


async def test_gemini_adapter_logs_request_and_delivered_payload_safely(caplog: Any) -> None:
    import logging

    from pydantic import BaseModel

    from app.providers.gemini.adapter import GeminiAdapter
    from app.providers.gemini.debug_log import sanitize_for_log

    assert sanitize_for_log({"api_key": "secret-123", "raw": b"binarydata"}) == {
        "api_key": "<redacted>",
        "raw": "<bytes len=10>",
    }

    class _Mini(BaseModel):
        answer: str

    adapter = GeminiAdapter("test-key")

    async def _fake_generate_content(**kwargs: Any) -> Any:
        return SimpleNamespace(
            text=json.dumps({"answer": "Verified tomato fact"}),
            candidates=[],
            usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=5),
        )

    adapter._client = SimpleNamespace(  # type: ignore[assignment]
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=_fake_generate_content))
    )

    with caplog.at_level(logging.INFO, logger="app.providers.gemini"):
        res = await adapter.generate_structured(
            model="gemini-3.8-flash",
            system_prompt="Be concise.",
            user_prompt="Tell me one ketchup fact.",
            response_schema=_Mini,
        )

    assert res.parsed_json["answer"] == "Verified tomato fact"
    assert "[Gemini >> REQUEST]" in caplog.text
    assert "Tell me one ketchup fact." in caplog.text
    assert "[Gemini << DELIVERED]" in caplog.text
    assert "Verified tomato fact" in caplog.text
