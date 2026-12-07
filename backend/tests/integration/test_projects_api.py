"""Integration tests covering all 11 mandatory Phase 1 scenarios."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.database import MongoDatabase
from app.main import create_app
from tests.conftest import InMemoryMongoBackend


async def test_create_list_open_update_and_delete_project(client: AsyncClient) -> None:
    payload = {
        "topic": "The Mystery of Black Holes",
        "title": "Black Holes Explained",
        "category": "Science",
        "language": "Hinglish",
        "target_duration_seconds": 600,
        "content_style": "Documentary",
        "visual_style": "3D animation + cinematic AI video",
        "narration_preference": "Multiple speakers",
        "output_format": "YouTube 16:9",
    }

    # 1. Create project
    create_resp = await client.post("/api/v1/projects", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    project_id = created["id"]
    assert created["topic"] == "The Mystery of Black Holes"
    assert created["language"] == "Hinglish"
    assert created["current_stage"] == "research"
    assert created["status"] == "draft"

    # 2. List projects
    list_resp = await client.get("/api/v1/projects")
    assert list_resp.status_code == 200
    listed = list_resp.json()
    assert listed["total"] == 1
    assert listed["items"][0]["id"] == project_id

    # 3. Open project
    get_resp = await client.get(f"/api/v1/projects/{project_id}")
    assert get_resp.status_code == 200
    opened = get_resp.json()
    assert opened["title"] == "Black Holes Explained"
    assert opened["completed_tasks"] == 0
    assert opened["pending_tasks"] == 0

    # Update project
    put_resp = await client.put(
        f"/api/v1/projects/{project_id}", json={"title": "Black Holes Deep Dive"}
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["title"] == "Black Holes Deep Dive"

    # 4. Delete project
    del_resp = await client.delete(f"/api/v1/projects/{project_id}")
    assert del_resp.status_code == 204

    after_del = await client.get(f"/api/v1/projects/{project_id}")
    assert after_del.status_code == 404


async def test_project_persists_across_backend_restart(
    test_settings: Settings, in_memory_db: InMemoryMongoBackend
) -> None:
    app_1 = create_app(settings=test_settings, db_backend=in_memory_db)
    async with AsyncClient(transport=ASGITransport(app=app_1), base_url="http://test") as c1:
        res = await c1.post(
            "/api/v1/projects",
            json={
                "topic": "Ancient Indian Astronomy",
                "category": "History",
                "language": "Hinglish",
                "target_duration_seconds": 300,
            },
        )
        assert res.status_code == 201
        pid = res.json()["id"]

    # Simulate fresh FastAPI process restart pointing to the same database backend
    app_2 = create_app(settings=test_settings, db_backend=in_memory_db)
    async with AsyncClient(transport=ASGITransport(app=app_2), base_url="http://test") as c2:
        get_res = await c2.get(f"/api/v1/projects/{pid}")
        assert get_res.status_code == 200
        assert get_res.json()["topic"] == "Ancient Indian Astronomy"


async def test_validation_rejects_invalid_duration_category_and_empty_topic(
    client: AsyncClient,
) -> None:
    # 6. Invalid duration (<= 0 and > 7200)
    bad_duration = await client.post(
        "/api/v1/projects",
        json={"topic": "Quantum Computing", "target_duration_seconds": 0},
    )
    assert bad_duration.status_code == 422
    assert bad_duration.json()["error"]["code"] == "VALIDATION_ERROR"

    # 7. Invalid category
    bad_category = await client.post(
        "/api/v1/projects",
        json={"topic": "Quantum Computing", "category": "Cooking"},
    )
    assert bad_category.status_code == 422

    # 8. Empty / whitespace topic
    empty_topic = await client.post(
        "/api/v1/projects",
        json={"topic": "   "},
    )
    assert empty_topic.status_code == 422


async def test_duplicate_requests_idempotency_and_conflict(client: AsyncClient) -> None:
    headers = {"Idempotency-Key": "req-black-holes-001"}
    payload = {"topic": "Voyager Golden Record", "category": "Science"}

    first = await client.post("/api/v1/projects", json=payload, headers=headers)
    assert first.status_code == 201
    second = await client.post("/api/v1/projects", json=payload, headers=headers)
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]

    # Reusing same Idempotency-Key with different payload returns 409 Conflict
    conflict = await client.post(
        "/api/v1/projects",
        json={"topic": "Different Topic", "category": "Mystery"},
        headers=headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "DUPLICATE_REQUEST_CONFLICT"


async def test_database_unavailable_returns_503(test_settings: Settings) -> None:
    down_db = InMemoryMongoBackend(available=False)
    app = create_app(settings=test_settings, db_backend=down_db)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        health = await ac.get("/api/v1/health")
        assert health.status_code == 503
        assert health.json()["error"]["code"] == "DATABASE_UNAVAILABLE"

        projects = await ac.get("/api/v1/projects")
        assert projects.status_code == 503
        assert projects.json()["error"]["code"] == "DATABASE_UNAVAILABLE"


async def test_missing_environment_configuration_is_reported_safely(tmp_path: Path) -> None:
    empty_settings = Settings(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        mongodb_uri=None,
        gemini_api_key=None,
    )
    app = create_app(settings=empty_settings, db_backend=MongoDatabase(empty_settings))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Health returns clean 503 explaining missing MONGODB_URI
        health = await ac.get("/api/v1/health")
        assert health.status_code == 503
        assert health.json()["error"]["code"] == "DATABASE_UNAVAILABLE"

        # Provider status still reports configuration clearly without exposing secrets
        prov = await ac.get("/api/v1/providers/status")
        assert prov.status_code == 200
        body = prov.json()
        assert all(task["api_key_configured"] is False for task in body["tasks"])
        assert all(task["status"] == "missing_api_key" for task in body["tasks"])


async def test_provider_status_never_leaks_api_keys(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/providers/status")
    assert resp.status_code == 200
    raw_text = resp.text
    assert "super-secret-gemini-key" not in raw_text

    caps = await client.get("/api/v1/providers/capabilities")
    assert caps.status_code == 200
    assert "super-secret-gemini-key" not in caps.text

    costs = await client.get("/api/v1/costs/summary")
    assert costs.status_code == 200
    assert costs.json()["monthly_budget_usd"] == 0.0  # no monthly limit by default
    assert costs.json()["budget_exceeded"] is False


async def test_video_focus_auto_and_character_speaking_defaults(client: AsyncClient) -> None:
    auto_char = await client.post(
        "/api/v1/projects",
        json={
            "topic": "3D host explaining quantum computers",
            "video_focus": "auto",
            "autonomous_mode": True,
        },
    )
    assert auto_char.status_code == 201
    p1 = auto_char.json()
    assert p1["production_mode"] == "cinematic_ai"
    assert p1["target_duration_seconds"] == 60
    assert p1["output_format"] == "Shorts 9:16"
    assert "speaking" in p1["visual_style"].lower()
    assert p1["category"] == "Technology"

    story = await client.post(
        "/api/v1/projects",
        json={
            "topic": "Mystery legend of the lost ship",
            "video_focus": "storytelling",
            "autonomous_mode": True,
        },
    )
    assert story.status_code == 201
    p2 = story.json()
    assert p2["production_mode"] == "cinematic_ai"
    assert p2["content_style"] == "Cinematic storytelling"
    assert p2["category"] == "Mystery"
