"""Cloud MongoDB async connection lifecycle and collection abstractions."""

from __future__ import annotations

import logging
from typing import Any, Protocol

from pymongo import ASCENDING, DESCENDING, AsyncMongoClient
from pymongo.errors import PyMongoError

from app.config import Settings
from app.core.exceptions import DatabaseUnavailableError

logger = logging.getLogger(__name__)


class CollectionProtocol(Protocol):
    """Minimal async collection interface used by repositories (Mongo or in-memory test double)."""

    async def insert_one(self, document: dict[str, Any]) -> Any: ...
    async def find_one(self, filter: dict[str, Any]) -> dict[str, Any] | None: ...
    def find(self, filter: dict[str, Any] | None = None) -> Any: ...
    async def update_one(
        self, filter: dict[str, Any], update: dict[str, Any], upsert: bool = False
    ) -> Any: ...
    async def delete_one(self, filter: dict[str, Any]) -> Any: ...
    async def delete_many(self, filter: dict[str, Any]) -> Any: ...
    async def count_documents(self, filter: dict[str, Any]) -> int: ...


class DatabaseBackend(Protocol):
    """Abstraction over MongoDB database access for production and tests."""

    async def connect(self) -> None: ...
    async def ping(self) -> bool: ...
    async def ensure_indexes(self) -> None: ...
    async def close(self) -> None: ...
    def collection(self, name: str) -> CollectionProtocol: ...


class MongoDatabase:
    """PyMongo AsyncMongoClient wrapper for Cloud MongoDB Atlas."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: AsyncMongoClient | None = None

    def _require_client(self) -> AsyncMongoClient:
        if not self._settings.has_mongodb_uri():
            raise DatabaseUnavailableError(
                "MONGODB_URI is not configured.",
                recovery_hint="Set MONGODB_URI in .env to your MongoDB connection string.",
            )
        if self._client is None:
            self._client = AsyncMongoClient(
                self._settings.mongodb_uri.get_secret_value(),  # type: ignore[union-attr]
                serverSelectionTimeoutMS=self._settings.mongodb_timeout_ms,
                connectTimeoutMS=self._settings.mongodb_timeout_ms,
            )
        return self._client

    async def connect(self) -> None:
        client = self._require_client()
        try:
            await client.admin.command("ping")
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Unable to connect to Cloud MongoDB.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def ping(self) -> bool:
        try:
            client = self._require_client()
            result = await client.admin.command("ping")
            return bool(result.get("ok"))
        except DatabaseUnavailableError:
            return False
        except PyMongoError as exc:
            logger.warning("MongoDB ping failed: %s", type(exc).__name__)
            return False

    async def ensure_indexes(self) -> None:
        client = self._require_client()
        db = client[self._settings.mongodb_db_name]
        try:
            await db["projects"].create_index([("id", ASCENDING)], unique=True)
            await db["projects"].create_index([("created_at", DESCENDING)])
            await db["projects"].create_index(
                [("idempotency_key", ASCENDING)],
                unique=True,
                sparse=True,
            )

            await db["generation_jobs"].create_index([("id", ASCENDING)], unique=True)
            await db["generation_jobs"].create_index(
                [("project_id", ASCENDING), ("created_at", DESCENDING)]
            )

            await db["assets"].create_index([("id", ASCENDING)], unique=True)
            await db["assets"].create_index([("project_id", ASCENDING), ("created_at", DESCENDING)])
            await db["assets"].create_index([("cache_key", ASCENDING)])

            await db["provider_configurations"].create_index(
                [("task_type", ASCENDING)], unique=True
            )

            await db["cost_records"].create_index([("id", ASCENDING)], unique=True)
            await db["cost_records"].create_index(
                [("project_id", ASCENDING), ("created_at", DESCENDING)]
            )

            await db["research_documents"].create_index([("id", ASCENDING)], unique=True)
            await db["research_documents"].create_index(
                [("project_id", ASCENDING), ("created_at", DESCENDING)]
            )

            await db["sources"].create_index([("id", ASCENDING)], unique=True)
            await db["sources"].create_index(
                [("project_id", ASCENDING), ("research_id", ASCENDING)]
            )

            await db["scripts"].create_index([("id", ASCENDING)], unique=True)
            await db["scripts"].create_index(
                [("project_id", ASCENDING), ("created_at", DESCENDING)]
            )

            await db["script_versions"].create_index([("id", ASCENDING)], unique=True)
            await db["script_versions"].create_index(
                [
                    ("project_id", ASCENDING),
                    ("script_id", ASCENDING),
                    ("version_number", DESCENDING),
                ]
            )

            await db["characters"].create_index([("id", ASCENDING)], unique=True)
            await db["characters"].create_index(
                [("project_id", ASCENDING), ("speaker_key", ASCENDING)]
            )

            await db["dialogues"].create_index([("id", ASCENDING)], unique=True)
            await db["dialogues"].create_index(
                [("project_id", ASCENDING), ("order_index", ASCENDING)]
            )

            await db["storyboards"].create_index([("id", ASCENDING)], unique=True)
            await db["storyboards"].create_index(
                [("project_id", ASCENDING), ("created_at", DESCENDING)]
            )

            await db["scenes"].create_index([("id", ASCENDING)], unique=True)
            await db["scenes"].create_index([("project_id", ASCENDING), ("order_index", ASCENDING)])

            await db["meme_assets"].create_index([("id", ASCENDING)], unique=True)
            await db["meme_assets"].create_index([("category", ASCENDING)])

            await db["meme_placements"].create_index([("id", ASCENDING)], unique=True)
            await db["meme_placements"].create_index(
                [("project_id", ASCENDING), ("scene_id", ASCENDING)]
            )

            await db["render_jobs"].create_index([("id", ASCENDING)], unique=True)
            await db["render_jobs"].create_index(
                [("project_id", ASCENDING), ("created_at", DESCENDING)]
            )

            await db["exports"].create_index([("id", ASCENDING)], unique=True)
            await db["exports"].create_index(
                [("project_id", ASCENDING), ("created_at", DESCENDING)]
            )

            await db["shorts"].create_index([("id", ASCENDING)], unique=True)
            await db["shorts"].create_index([("project_id", ASCENDING), ("created_at", DESCENDING)])

            await db["publishing_metadata"].create_index([("id", ASCENDING)], unique=True)
            await db["publishing_metadata"].create_index([("project_id", ASCENDING)], unique=True)

            await db["audit_logs"].create_index([("id", ASCENDING)], unique=True)
            await db["audit_logs"].create_index(
                [("project_id", ASCENDING), ("created_at", DESCENDING)]
            )

            # Reference Video Learning Studio & AI Director collections
            await db["reference_collections"].create_index([("id", ASCENDING)], unique=True)
            await db["reference_collections"].create_index([("name", ASCENDING)])

            await db["reference_videos"].create_index([("id", ASCENDING)], unique=True)
            await db["reference_videos"].create_index(
                [("collection_id", ASCENDING), ("created_at", DESCENDING)]
            )

            await db["reference_scenes"].create_index([("id", ASCENDING)], unique=True)
            await db["reference_scenes"].create_index(
                [("reference_id", ASCENDING), ("scene_index", ASCENDING)]
            )

            await db["creative_skills"].create_index([("id", ASCENDING)], unique=True)
            await db["creative_skills"].create_index(
                [("validation_status", ASCENDING), ("updated_at", DESCENDING)]
            )

            await db["creative_skill_versions"].create_index([("id", ASCENDING)], unique=True)
            await db["creative_skill_versions"].create_index(
                [("skill_id", ASCENDING), ("version_number", DESCENDING)]
            )

            await db["studio_learnings"].create_index([("id", ASCENDING)], unique=True)
            await db["studio_learnings"].create_index([("created_at", DESCENDING)])

            await db["director_plans"].create_index([("id", ASCENDING)], unique=True)
            await db["director_plans"].create_index(
                [("project_id", ASCENDING), ("created_at", DESCENDING)]
            )

            await db["quality_evaluations"].create_index([("id", ASCENDING)], unique=True)
            await db["quality_evaluations"].create_index(
                [("project_id", ASCENDING), ("created_at", DESCENDING)]
            )
        except PyMongoError as exc:
            raise DatabaseUnavailableError(
                "Failed to initialize MongoDB indexes.",
                details={"reason": type(exc).__name__},
            ) from exc

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None

    def collection(self, name: str) -> CollectionProtocol:
        client = self._require_client()
        return client[self._settings.mongodb_db_name][name]
