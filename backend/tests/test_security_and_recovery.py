"""Security, checkpoint restoration, cancellation, and failure-recovery regression tests."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.agents.base import RunContext
from app.api.main import create_app
from app.config import Settings
from app.graph.workflow import build_editorial_graph
from app.schemas.domain import RunDetail, utc_now_iso
from app.services.errors import ProviderAuthError, ProviderError
from app.services.runner import build_initial_state_from_run
from app.services.search_client import TavilySearchClient
from app.storage.sqlite_repo import SQLiteRunRepository
from tests.conftest import (
    ScriptedLLMClient,
    ScriptedSearchClient,
    sample_planner_payload,
    sample_researcher_payload,
    sample_reviewer_payload,
    sample_sources,
    sample_writer_payload,
)


async def test_checkpoint_persists_and_restores_state(tmp_path: Path, temp_repo, event_bus) -> None:
    ckpt_path = tmp_path / "restore_ckpt.sqlite"
    run = RunDetail(
        id="run_ckpt_1",
        topic="Checkpoint persistence test",
        content_format="article",
        target_audience="Engineers",
        tone="technical",
        status="queued",
        max_revisions=1,
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    llm = ScriptedLLMClient(
        [
            sample_planner_payload(),
            sample_researcher_payload(),
            sample_writer_payload(title="Checkpointed Article"),
            sample_reviewer_payload(decision="approved", base_score=8.5),
        ]
    )
    search = ScriptedSearchClient(lambda _q, _m: sample_sources())
    ctx = RunContext(
        run_id=run.id,
        llm_client=llm,
        search_client=search,
        repository=temp_repo,
        event_bus=event_bus,
    )

    state_input = build_initial_state_from_run(
        run,
        max_content_length=24000,
        max_search_queries=3,
        max_results_per_query=5,
        approval_score_threshold=7.5,
    )
    config = {"configurable": {"thread_id": run.id}}

    async with AsyncSqliteSaver.from_conn_string(str(ckpt_path)) as saver:
        graph = build_editorial_graph(ctx, start_from="planner", checkpointer=saver)
        await graph.ainvoke(state_input, config=config)

    # Re-open a fresh saver connection to prove durable disk checkpoint restoration
    async with AsyncSqliteSaver.from_conn_string(str(ckpt_path)) as saver2:
        graph2 = build_editorial_graph(ctx, start_from="planner", checkpointer=saver2)
        snapshot = await graph2.aget_state(config)
        assert snapshot.values["current_draft"].title == "Checkpointed Article"
        assert snapshot.values["current_review"].decision == "approved"
        assert len(snapshot.values["executions"]) == 4


class _SlowLLMClient(ScriptedLLMClient):
    async def generate_structured(self, **kwargs):
        await asyncio.sleep(2.0)
        return await super().generate_structured(**kwargs)


async def test_cancel_active_run_and_block_concurrent_draft_edit(tmp_path: Path) -> None:
    db_path = tmp_path / "cancel.db"
    repo = SQLiteRunRepository(db_path)
    await repo.initialize()

    def settings_fn() -> Settings:
        return Settings(
            _env_file=None,  # type: ignore[call-arg]
            GEMINI_API_KEY="k",
            TAVILY_API_KEY="t",
            DATABASE_URL=str(db_path),
            CHECKPOINT_DB_PATH=str(tmp_path / "ckpt.sqlite"),
        )

    app = create_app(
        settings_factory=settings_fn,
        repository=repo,
        llm_client_override=_SlowLLMClient([sample_planner_payload()]),
        search_client_override=ScriptedSearchClient(),
        enable_checkpointer=False,
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/runs",
            json={
                "topic": "Long-running workflow cancellation check",
                "content_format": "article",
                "target_audience": "Developers",
                "tone": "technical",
            },
        )
        assert res.status_code == 202
        assert res.headers["x-content-type-options"] == "nosniff"
        assert res.headers["x-frame-options"] == "DENY"
        run_id = res.json()["id"]

        await asyncio.sleep(0.05)
        # Concurrent edit must be blocked with 409
        edit_res = await client.patch(
            f"/api/runs/{run_id}/draft",
            json={"content_markdown": "Trying to edit mid-run."},
        )
        assert edit_res.status_code == 409

        # Cancel active workflow
        cancel_res = await client.post(f"/api/runs/{run_id}/cancel")
        assert cancel_res.status_code == 200
        assert cancel_res.json()["cancelled"] is True

        await asyncio.sleep(0.1)
        after = await client.get(f"/api/runs/{run_id}")
        assert after.status_code == 200
        assert after.json()["status"] == "cancelled"


async def test_workflow_persists_failed_status_on_midrun_llm_error(tmp_path: Path) -> None:
    db_path = tmp_path / "fail.db"
    repo = SQLiteRunRepository(db_path)
    await repo.initialize()

    def settings_fn() -> Settings:
        return Settings(
            _env_file=None,  # type: ignore[call-arg]
            GEMINI_API_KEY="k",
            TAVILY_API_KEY="t",
            DATABASE_URL=str(db_path),
            CHECKPOINT_DB_PATH=str(tmp_path / "ckpt.sqlite"),
        )

    app = create_app(
        settings_factory=settings_fn,
        repository=repo,
        llm_client_override=ScriptedLLMClient(
            [
                sample_planner_payload(),
                sample_researcher_payload(),
                ProviderError("Simulated upstream outage", provider="gemini", retryable=False),
            ]
        ),
        search_client_override=ScriptedSearchClient(lambda _q, _m: sample_sources()),
        enable_checkpointer=False,
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            "/api/runs",
            json={
                "topic": "Failure persistence test topic",
                "content_format": "article",
                "target_audience": "Developers",
                "tone": "technical",
            },
        )
        assert res.status_code == 202
        run_id = res.json()["id"]

        for _ in range(40):
            data = (await client.get(f"/api/runs/{run_id}")).json()
            if data["status"] == "failed":
                break
            await asyncio.sleep(0.05)

        assert data["status"] == "failed"
        assert "Simulated upstream outage" in data["error_message"]
        assert data["executions"][-1]["agent_name"] == "writer"
        assert data["executions"][-1]["status"] == "failed"


async def test_live_revision_count_updates_and_export_escapes_yaml(tmp_path: Path) -> None:
    db_path = tmp_path / "export.db"
    repo = SQLiteRunRepository(db_path)
    await repo.initialize()

    def settings_fn() -> Settings:
        return Settings(
            _env_file=None,  # type: ignore[call-arg]
            GEMINI_API_KEY="k",
            TAVILY_API_KEY="t",
            DATABASE_URL=str(db_path),
        )

    app = create_app(
        settings_factory=settings_fn,
        repository=repo,
        llm_client_override=ScriptedLLMClient(
            [
                sample_planner_payload(),
                sample_researcher_payload(),
                sample_writer_payload(title='AI "2026": Safe\\Export'),
                sample_reviewer_payload(decision="approved", base_score=8.5),
            ]
        ),
        search_client_override=ScriptedSearchClient(lambda _q, _m: sample_sources()),
        enable_checkpointer=False,
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Reject extremely long topic
        too_long = await client.post(
            "/api/runs",
            json={
                "topic": "A" * 500,
                "content_format": "article",
                "target_audience": "Students",
                "tone": "analytical",
            },
        )
        assert too_long.status_code == 422

        res = await client.post(
            "/api/runs",
            json={
                "topic": "YAML escaping test in markdown export",
                "content_format": "article",
                "target_audience": 'CS "beginner" devs',
                "tone": "analytical",
            },
        )
        run_id = res.json()["id"]
        for _ in range(40):
            data = (await client.get(f"/api/runs/{run_id}")).json()
            if data["status"] == "approved":
                break
            await asyncio.sleep(0.05)

        exp = await client.get(f"/api/runs/{run_id}/export")
        assert exp.status_code == 200
        assert 'title: "AI \\"2026\\": Safe\\\\Export"' in exp.text
        assert 'audience: "CS \\"beginner\\" devs"' in exp.text


async def test_tavily_client_classifies_auth_error_and_handles_empty() -> None:
    with patch("tavily.AsyncTavilyClient") as mock_tavily:
        instance = mock_tavily.return_value

        async def bad_auth(**_kwargs):
            raise RuntimeError("401 Unauthorized: invalid api key")

        instance.search.side_effect = bad_auth
        client = TavilySearchClient(api_key="bad-key", max_retries=0)
        with pytest.raises(ProviderAuthError):
            await client.search("test query")

    with patch("tavily.AsyncTavilyClient") as mock_tavily:
        instance = mock_tavily.return_value

        async def empty_res(**_kwargs):
            return {"results": []}

        instance.search.side_effect = empty_res
        client = TavilySearchClient(api_key="ok-key", max_retries=0)
        assert await client.search("obscure query") == []


async def test_repository_health_check_reports_failure_for_bad_path(tmp_path: Path) -> None:
    # A directory path cannot be opened as a SQLite file
    bad_dir = tmp_path / "is_a_directory"
    bad_dir.mkdir()
    repo = SQLiteRunRepository(bad_dir)
    assert await repo.health_check() is False
