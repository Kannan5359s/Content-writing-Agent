"""Tests for FastAPI validation, missing-credential behavior, and config safety."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.api.main import create_app
from app.config import Settings
from app.storage.sqlite_repo import SQLiteRunRepository


async def test_health_and_create_run_fail_honestly_without_credentials(tmp_path: Path) -> None:
    def missing_settings() -> Settings:
        return Settings(
            _env_file=None,  # type: ignore[call-arg]
            GEMINI_API_KEY=None,
            TAVILY_API_KEY=None,
            DATABASE_URL=str(tmp_path / "nocreds.db"),
            CHECKPOINT_DB_PATH=str(tmp_path / "ckpt.sqlite"),
        )

    repo = SQLiteRunRepository(tmp_path / "nocreds.db")
    await repo.initialize()
    app = create_app(
        settings_factory=missing_settings,
        repository=repo,
        enable_checkpointer=False,
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        health_res = await client.get("/api/health")
        assert health_res.status_code == 200
        body = health_res.json()
        assert body["database_ok"] is True
        assert body["config"]["ready"] is False
        assert "GEMINI_API_KEY" in body["config"]["missing_credentials"]
        assert "TAVILY_API_KEY" in body["config"]["missing_credentials"]
        # Ensure no secret field/value is exposed on config object
        assert "gemini_api_key" not in body["config"]
        assert "tavily_api_key" not in body["config"]

        create_res = await client.post(
            "/api/runs",
            json={
                "topic": "Real multi-agent editorial workflows in 2026",
                "content_format": "article",
                "target_audience": "AI engineers",
                "tone": "technical",
            },
        )
        assert create_res.status_code == 503
        detail = create_res.json()["detail"]
        assert detail["error"] == "missing_credentials"
        assert set(detail["missing_credentials"]) == {"GEMINI_API_KEY", "TAVILY_API_KEY"}


async def test_request_validation_rejects_bad_inputs(tmp_path: Path) -> None:
    def settings_fn() -> Settings:
        return Settings(
            _env_file=None,  # type: ignore[call-arg]
            GEMINI_API_KEY="k",
            TAVILY_API_KEY="t",
            DATABASE_URL=str(tmp_path / "val.db"),
        )

    repo = SQLiteRunRepository(tmp_path / "val.db")
    await repo.initialize()
    app = create_app(settings_factory=settings_fn, repository=repo, enable_checkpointer=False)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        bad_res = await client.post(
            "/api/runs",
            json={
                "topic": "hi",  # Too short
                "content_format": "invalid_format",
                "target_audience": "???",  # No alphanumeric
                "max_revisions": 99,
            },
        )
        assert bad_res.status_code == 422

        missing_run = await client.get("/api/runs/run_does_not_exist")
        assert missing_run.status_code == 404
