"""Integration tests for Phase 2 Research and Script Generation workflows."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.core.exceptions import ProviderExecutionError
from app.main import create_app
from app.providers.base import ProviderCallResult
from app.providers.executor import ProviderExecutor
from app.providers.mock_adapter import MockTextAdapter
from app.providers.registry import ProviderRegistry
from tests.conftest import InMemoryMongoBackend


def _mock_settings(tmp_path: Path, **overrides) -> Settings:
    defaults = dict(
        _env_file=None,
        storage_root=str(tmp_path / "storage"),
        video_output_dir=str(tmp_path / "storage" / "exports"),
        mongodb_uri="mongodb+srv://user:pass@example.mongodb.net/",
        text_provider="mock",
        text_model="mock-model-v1",
        research_provider="mock",
        research_model="mock-model-v1",
        structure_provider="mock",
        structure_model="mock-model-v1",
        max_retries=1,
    )
    defaults.update(overrides)
    return Settings(**defaults)


async def test_full_research_to_script_edit_version_and_restart_persistence(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    settings = _mock_settings(tmp_path)
    app1 = create_app(settings=settings, db_backend=db)

    async with AsyncClient(transport=ASGITransport(app=app1), base_url="http://test") as c1:
        proj = await c1.post(
            "/api/v1/projects",
            json={
                "topic": "The Mystery of Black Holes",
                "category": "Science",
                "language": "Hinglish",
                "target_duration_seconds": 180,
            },
        )
        assert proj.status_code == 201
        pid = proj.json()["id"]

        # Script generation must fail before research is approved
        blocked = await c1.post(f"/api/v1/projects/{pid}/script", json={})
        assert blocked.status_code == 409
        assert blocked.json()["error"]["code"] == "RESEARCH_NOT_APPROVED"

        # Generate structured research
        res = await c1.post(f"/api/v1/projects/{pid}/research", json={})
        assert res.status_code == 200
        rdata = res.json()
        assert rdata["status"] == "draft"
        assert len(rdata["sources"]) >= 1
        assert rdata["sources"][0]["url"].startswith("https://")

        # Approve research
        appr = await c1.post(f"/api/v1/projects/{pid}/research/approve")
        assert appr.status_code == 200
        assert appr.json()["status"] == "approved"

        # Generate Hinglish script (Roman preference)
        sc = await c1.post(
            f"/api/v1/projects/{pid}/script",
            json={"hinglish_script_style": "roman"},
        )
        assert sc.status_code == 200
        sdata = sc.json()
        assert sdata["language"] == "Hinglish"
        assert sdata["current_version"] == 1
        assert len(sdata["sections"]) == 3
        original_ending_text = sdata["sections"][2]["narration_text"]

        # Transform ONLY 'discovery' section; unrelated sections must stay identical
        tr = await c1.post(
            f"/api/v1/projects/{pid}/script/sections/discovery/transform",
            json={"action": "expand"},
        )
        assert tr.status_code == 200
        tdata = tr.json()
        assert tdata["current_version"] == 2
        assert tdata["sections"][1]["narration_text"] != sdata["sections"][1]["narration_text"]
        assert tdata["sections"][0]["narration_text"] == sdata["sections"][0]["narration_text"]
        assert tdata["sections"][2]["narration_text"] == original_ending_text

        # Manual edit creates version 3
        edited_sections = tdata["sections"]
        edited_sections[0]["narration_text"] = "Custom edited opening hook line."
        upd = await c1.put(
            f"/api/v1/projects/{pid}/script",
            json={
                "title": tdata["title"],
                "hook": "Custom edited opening hook line.",
                "sections": edited_sections,
                "change_summary": "Manual hook polish",
            },
        )
        assert upd.status_code == 200
        assert upd.json()["current_version"] == 3

        # Version history lists v3, v2, v1; restore v1 creates v4
        vers = await c1.get(f"/api/v1/projects/{pid}/script/versions")
        assert vers.status_code == 200
        assert vers.json()["total"] == 3

        restored = await c1.post(f"/api/v1/projects/{pid}/script/versions/1/restore")
        assert restored.status_code == 200
        assert restored.json()["current_version"] == 4
        assert (
            restored.json()["sections"][0]["narration_text"]
            == sdata["sections"][0]["narration_text"]
        )

    # Simulate backend restart and verify edited script & research persist
    app2 = create_app(settings=settings, db_backend=db)
    async with AsyncClient(transport=ASGITransport(app=app2), base_url="http://test") as c2:
        persisted_research = await c2.get(f"/api/v1/projects/{pid}/research")
        assert persisted_research.status_code == 200
        assert persisted_research.json()["status"] == "approved"

        persisted_script = await c2.get(f"/api/v1/projects/{pid}/script")
        assert persisted_script.status_code == 200
        assert persisted_script.json()["current_version"] == 4


async def test_invalid_source_urls_filtered_from_ai_and_rejected_on_edit(
    tmp_path: Path,
) -> None:
    db = InMemoryMongoBackend(available=True)
    settings = _mock_settings(tmp_path)
    app = create_app(settings=settings, db_backend=db)

    class _BadUrlResearchAdapter(MockTextAdapter):
        async def generate_structured(self, **kwargs) -> ProviderCallResult:
            res = await super().generate_structured(**kwargs)
            assert res.parsed_json is not None
            res.parsed_json["sources"].append(
                {
                    "title": "Fake Placeholder",
                    "url": "https://example.com/fake-url",
                    "publisher": "Fake",
                    "snippet": "Should be rejected",
                }
            )
            res.parsed_json["sources"].append(
                {
                    "title": "Bad Scheme",
                    "url": "javascript:alert(1)",
                    "publisher": "Bad",
                    "snippet": "Unsafe",
                }
            )
            return res

    app.state.provider_executor = ProviderExecutor(
        settings,
        ProviderRegistry(settings),
        adapter_factory=lambda _p: _BadUrlResearchAdapter(),
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post("/api/v1/projects", json={"topic": "Dark Matter"})
        pid = proj.json()["id"]

        res = await ac.post(f"/api/v1/projects/{pid}/research", json={})
        assert res.status_code == 200
        data = res.json()
        assert len(data["sources"]) == 1
        assert "https://example.com/fake-url" in data["rejected_source_urls"]
        assert "javascript:alert(1)" in data["rejected_source_urls"]

        # Manual update with invalid source URL returns 422
        bad_edit = await ac.put(
            f"/api/v1/projects/{pid}/research",
            json={
                "sources": [
                    {"title": "Bad", "url": "not-a-valid-url", "publisher": "X", "snippet": ""}
                ]
            },
        )
        assert bad_edit.status_code == 422


async def test_provider_timeout_and_budget_enforcement(tmp_path: Path) -> None:
    db = InMemoryMongoBackend(available=True)
    settings = _mock_settings(tmp_path, max_retries=1, monthly_budget_usd=0.0001)
    app = create_app(settings=settings, db_backend=db)

    class _TimeoutAdapter:
        provider_name = "mock"

        async def generate_structured(self, **kwargs) -> ProviderCallResult:
            raise ProviderExecutionError(
                "Provider timed out",
                code="PROVIDER_TIMEOUT",
                status_code=504,
                retryable=True,
            )

    app.state.provider_executor = ProviderExecutor(
        settings,
        ProviderRegistry(settings),
        adapter_factory=lambda _p: _TimeoutAdapter(),
    )

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        proj = await ac.post("/api/v1/projects", json={"topic": "Neutron Stars"})
        pid = proj.json()["id"]

        timed_out = await ac.post(f"/api/v1/projects/{pid}/research", json={})
        assert timed_out.status_code == 504
        assert timed_out.json()["error"]["code"] == "PROVIDER_TIMEOUT"

        # Seed a cost record exceeding monthly_budget_usd=0.0001
        await db.collection("cost_records").insert_one(
            {
                "id": "cost-1",
                "project_id": pid,
                "provider": "gemini",
                "model": "gemini-2.5-flash",
                "task_type": "research",
                "estimated_cost_usd": 0.01,
                "actual_cost_usd": 0.01,
                "created_at": proj.json()["created_at"],
            }
        )
        # Wait: ensure created_at is datetime so list_costs_since matches
        from datetime import UTC, datetime

        await db.collection("cost_records").update_one(
            {"id": "cost-1"}, {"$set": {"created_at": datetime.now(UTC)}}
        )

        budget_blocked = await ac.post(f"/api/v1/projects/{pid}/research", json={})
        assert budget_blocked.status_code == 402
        assert budget_blocked.json()["error"]["code"] == "BUDGET_EXCEEDED"
