"""Shared pytest fixtures including an in-memory Mongo-compatible test backend."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.core.exceptions import DatabaseUnavailableError
from app.main import create_app


@dataclass
class _InsertResult:
    inserted_id: str


@dataclass
class _UpdateResult:
    matched_count: int
    modified_count: int


@dataclass
class _DeleteResult:
    deleted_count: int


def _matches(doc: dict[str, Any], flt: dict[str, Any]) -> bool:
    for key, expected in flt.items():
        val = doc.get(key)
        if isinstance(expected, dict) and "$gte" in expected:
            bound = expected["$gte"]
            if not isinstance(val, datetime) or val < bound:
                return False
        elif val != expected:
            return False
    return True


class InMemoryAsyncCursor:
    """Async cursor supporting .sort() and async iteration."""

    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self._docs = [copy.deepcopy(d) for d in docs]
        self._idx = 0

    def sort(self, field: str, direction: int = 1) -> InMemoryAsyncCursor:
        self._docs.sort(
            key=lambda d: (d.get(field) is None, d.get(field) if d.get(field) is not None else 0),
            reverse=(direction < 0),
        )
        return self

    def __aiter__(self) -> InMemoryAsyncCursor:
        self._idx = 0
        return self

    async def __anext__(self) -> dict[str, Any]:
        if self._idx >= len(self._docs):
            raise StopAsyncIteration
        item = self._docs[self._idx]
        self._idx += 1
        return item


class InMemoryCollection:
    """Thread-safe-enough in-memory async MongoDB collection double for CI tests."""

    def __init__(self, docs: list[dict[str, Any]] | None = None) -> None:
        self.docs: list[dict[str, Any]] = docs if docs is not None else []

    async def insert_one(self, document: dict[str, Any]) -> _InsertResult:
        stored = copy.deepcopy(document)
        self.docs.append(stored)
        return _InsertResult(inserted_id=str(stored.get("id", "")))

    async def find_one(self, filter: dict[str, Any]) -> dict[str, Any] | None:
        for doc in self.docs:
            if _matches(doc, filter):
                return copy.deepcopy(doc)
        return None

    def find(self, filter: dict[str, Any] | None = None) -> InMemoryAsyncCursor:
        flt = filter or {}
        matched = [d for d in self.docs if _matches(d, flt)]
        return InMemoryAsyncCursor(matched)

    async def update_one(
        self, filter: dict[str, Any], update: dict[str, Any], upsert: bool = False
    ) -> _UpdateResult:
        for idx, doc in enumerate(self.docs):
            if _matches(doc, filter):
                if "$set" in update:
                    self.docs[idx].update(copy.deepcopy(update["$set"]))
                return _UpdateResult(matched_count=1, modified_count=1)
        if upsert:
            new_doc = copy.deepcopy(filter)
            if "$setOnInsert" in update:
                new_doc.update(copy.deepcopy(update["$setOnInsert"]))
            if "$set" in update:
                new_doc.update(copy.deepcopy(update["$set"]))
            self.docs.append(new_doc)
            return _UpdateResult(matched_count=0, modified_count=1)
        return _UpdateResult(matched_count=0, modified_count=0)

    async def delete_one(self, filter: dict[str, Any]) -> _DeleteResult:
        for idx, doc in enumerate(self.docs):
            if _matches(doc, filter):
                self.docs.pop(idx)
                return _DeleteResult(deleted_count=1)
        return _DeleteResult(deleted_count=0)

    async def delete_many(self, filter: dict[str, Any]) -> _DeleteResult:
        before = len(self.docs)
        self.docs = [d for d in self.docs if not _matches(d, filter)]
        return _DeleteResult(deleted_count=before - len(self.docs))

    async def count_documents(self, filter: dict[str, Any]) -> int:
        return sum(1 for d in self.docs if _matches(d, filter))


class InMemoryMongoBackend:
    """In-memory MongoDB backend persisting across app restarts within a test."""

    def __init__(self, *, available: bool = True) -> None:
        self.available = available
        self._collections: dict[str, InMemoryCollection] = {}

    async def connect(self) -> None:
        if not self.available:
            raise DatabaseUnavailableError("Simulated MongoDB outage.")

    async def ping(self) -> bool:
        return self.available

    async def ensure_indexes(self) -> None:
        if not self.available:
            raise DatabaseUnavailableError("Simulated MongoDB outage.")

    async def close(self) -> None:
        return None

    def collection(self, name: str) -> InMemoryCollection:
        if not self.available:
            raise DatabaseUnavailableError("Simulated MongoDB outage.")
        if name not in self._collections:
            self._collections[name] = InMemoryCollection()
        return self._collections[name]


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        storage_root=str(tmp_path / "storage"),
        video_output_dir=str(tmp_path / "storage" / "exports"),
        mongodb_uri="mongodb+srv://user:pass@example.mongodb.net/",
        mongodb_db_name="ai_creator_studio_test",
        gemini_api_key="super-secret-gemini-key",
    )


@pytest.fixture
def in_memory_db() -> InMemoryMongoBackend:
    return InMemoryMongoBackend(available=True)


@pytest.fixture
async def client(test_settings: Settings, in_memory_db: InMemoryMongoBackend) -> AsyncClient:
    app = create_app(settings=test_settings, db_backend=in_memory_db)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


@pytest.fixture(autouse=True)
def _fast_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    """Real back-off is 1-60 s; tests exercise the same logic without waiting."""
    import app.providers.resilience as resilience

    monkeypatch.setattr(resilience, "TRANSIENT_BASE_SECONDS", 0.0)
    monkeypatch.setattr(resilience, "RATE_LIMIT_BASE_SECONDS", 0.0)
    resilience.QUOTA.reset()  # quota blocks/counts never leak from one test into the next



@pytest.fixture(autouse=True)
def _offline_sound_effects(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never shell out to FFmpeg to synthesize SFX: write a tiny placeholder instead."""
    import app.services.post_production as post_production
    import app.services.render_service as render_service

    async def _fake_ensure_sound(storage, _ffmpeg_exe, name):  # type: ignore[no-untyped-def]
        from app.services.sound_effects import LIBRARY

        if name not in LIBRARY:
            return None
        out = storage.resolve_within_root("sfx_library", f"{name}.wav")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"RIFF0000WAVE")
        return out

    monkeypatch.setattr(render_service, "ensure_sound", _fake_ensure_sound)
    monkeypatch.setattr(post_production, "ensure_sound", _fake_ensure_sound)


@pytest.fixture(autouse=True)
def _no_storyboard_review_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    """Most tests run autopilot end to end; the human review gate is tested explicitly."""
    monkeypatch.setenv("AUTOPILOT_STORYBOARD_REVIEW", "false")
