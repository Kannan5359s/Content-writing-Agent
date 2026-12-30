"""Quest 2 — Category 6: Concurrent Execution & State Isolation (Q2-CC-01 .. Q2-CC-05)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.api.main import create_app
from app.config import Settings
from app.schemas.domain import PlannerOutput, ResearchOutput, RunDetail, utc_now_iso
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


class _RoutedLLMClient:
    """Thread/task-safe scripted LLM routing responses by topic marker in prompt."""

    model_name = "test-routed-gemini"

    async def generate_structured(self, *, system_instruction, prompt, response_schema, temperature=0.2):
        from app.services.llm_client import LLMResponseMeta

        await asyncio.sleep(0.04)
        name = response_schema.__name__
        if name == "PlannerLLMOutput":
            data = sample_planner_payload()
        elif name == "ResearcherLLMOutput":
            data = sample_researcher_payload()
        elif name == "WriterLLMOutput":
            tag = "Alpha" if "ALPHA_TOPIC" in prompt else "Beta" if "BETA_TOPIC" in prompt else "Gamma"
            data = sample_writer_payload(title=f"Isolated Title {tag}")
        else:
            data = sample_reviewer_payload(decision="approved", base_score=8.5)
        return response_schema.model_validate(data), LLMResponseMeta(model_used=self.model_name)


async def test_q2_cc_01_parallel_workflows_isolate_state_cleanly(tmp_path: Path) -> None:
    db_path = tmp_path / "cc1.db"
    repo = SQLiteRunRepository(db_path)
    await repo.initialize()
    app = create_app(
        settings_factory=lambda: Settings(_env_file=None, GEMINI_API_KEY="k", TAVILY_API_KEY="t", DATABASE_URL=str(db_path)),  # type: ignore[call-arg]
        repository=repo,
        llm_client_override=_RoutedLLMClient(),
        search_client_override=ScriptedSearchClient(lambda _q, _m: sample_sources()),
        enable_checkpointer=False,
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        r1, r2, r3 = await asyncio.gather(
            client.post("/api/runs", json={"topic": "ALPHA_TOPIC energy comparison", "content_format": "article", "target_audience": "Devs", "tone": "analytical"}),
            client.post("/api/runs", json={"topic": "BETA_TOPIC battery chemistry", "content_format": "briefing", "target_audience": "Devs", "tone": "analytical"}),
            client.post("/api/runs", json={"topic": "GAMMA_TOPIC storage policy", "content_format": "essay", "target_audience": "Devs", "tone": "analytical"}),
        )
        ids = [r1.json()["id"], r2.json()["id"], r3.json()["id"]]
        assert len(set(ids)) == 3

        for _ in range(60):
            states = [(await client.get(f"/api/runs/{i}")).json() for i in ids]
            if all(s["status"] == "approved" for s in states):
                break
            await asyncio.sleep(0.05)

        titles = [s["final_draft"]["title"] for s in states]
        assert titles == ["Isolated Title Alpha", "Isolated Title Beta", "Isolated Title Gamma"]
        for s in states:
            assert len(s["executions"]) == 4
            assert len({e["run_id"] for e in s["events"]}) == 1
            assert s["events"][0]["run_id"] == s["id"]


async def test_q2_cc_02_simultaneous_regenerate_prevents_double_execution(tmp_path: Path) -> None:
    """Q2-CC-02: Two simultaneous POST /regenerate requests must not both return 202."""
    db_path = tmp_path / "cc2.db"
    repo = SQLiteRunRepository(db_path)
    await repo.initialize()

    run = RunDetail(
        id="q2_cc_02",
        topic="ALPHA_TOPIC regeneration race",
        content_format="article",
        target_audience="Devs",
        tone="analytical",
        status="approved",
        plan=PlannerOutput(**sample_planner_payload().model_dump()),
        research=ResearchOutput(research_status="complete", research_summary="ok", sources=sample_sources()),
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await repo.create_run(run)

    app = create_app(
        settings_factory=lambda: Settings(_env_file=None, GEMINI_API_KEY="k", TAVILY_API_KEY="t", DATABASE_URL=str(db_path)),  # type: ignore[call-arg]
        repository=repo,
        llm_client_override=_RoutedLLMClient(),
        search_client_override=ScriptedSearchClient(lambda _q, _m: sample_sources()),
        enable_checkpointer=False,
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        a, b = await asyncio.gather(
            client.post("/api/runs/q2_cc_02/regenerate", json={"instructions": "First"}),
            client.post("/api/runs/q2_cc_02/regenerate", json={"instructions": "Second"}),
        )
        statuses = sorted([a.status_code, b.status_code])
        assert statuses == [202, 409], f"Expected [202, 409] race lock, got {statuses}"
        await asyncio.sleep(0.3)


async def test_q2_cc_03_delete_active_run_cancels_cleanly_without_fk_crash(tmp_path: Path) -> None:
    """Q2-CC-03: Deleting a running workflow must not trigger unhandled FK constraint errors."""
    db_path = tmp_path / "cc3.db"
    repo = SQLiteRunRepository(db_path)
    await repo.initialize()

    class _SlowLLM:
        model_name = "slow-test"

        async def generate_structured(self, **_kwargs):
            await asyncio.sleep(1.5)
            raise AssertionError("Should have been cancelled")

    app = create_app(
        settings_factory=lambda: Settings(_env_file=None, GEMINI_API_KEY="k", TAVILY_API_KEY="t", DATABASE_URL=str(db_path)),  # type: ignore[call-arg]
        repository=repo,
        llm_client_override=_SlowLLM(),
        search_client_override=ScriptedSearchClient(),
        enable_checkpointer=False,
    )
    unhandled: list[Exception] = []
    loop = asyncio.get_running_loop()
    orig_handler = loop.get_exception_handler()
    loop.set_exception_handler(lambda _l, ctx: unhandled.append(ctx.get("exception") or Exception(ctx["message"])))
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.post("/api/runs", json={"topic": "Delete mid-run race", "content_format": "article", "target_audience": "Devs", "tone": "technical"})
            run_id = res.json()["id"]
            await asyncio.sleep(0.05)
            del_res = await client.delete(f"/api/runs/{run_id}")
            assert del_res.status_code == 204
            await asyncio.sleep(0.15)
            assert (await client.get(f"/api/runs/{run_id}")).status_code == 404
    finally:
        loop.set_exception_handler(orig_handler)

    assert unhandled == [], f"Unhandled background exceptions on delete: {unhandled}"


async def test_q2_cc_04_patch_draft_during_active_run_returns_409(tmp_path: Path) -> None:
    db_path = tmp_path / "cc4.db"
    repo = SQLiteRunRepository(db_path)
    await repo.initialize()

    class _SlowLLM:
        model_name = "slow-test"

        async def generate_structured(self, **_kwargs):
            await asyncio.sleep(0.6)
            return sample_planner_payload(), None

    app = create_app(
        settings_factory=lambda: Settings(_env_file=None, GEMINI_API_KEY="k", TAVILY_API_KEY="t", DATABASE_URL=str(db_path)),  # type: ignore[call-arg]
        repository=repo,
        llm_client_override=_SlowLLM(),
        search_client_override=ScriptedSearchClient(),
        enable_checkpointer=False,
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post("/api/runs", json={"topic": "Edit lock check", "content_format": "article", "target_audience": "Devs", "tone": "technical"})
        run_id = res.json()["id"]
        assert (await client.patch(f"/api/runs/{run_id}/draft", json={"content_markdown": "race"})).status_code == 409
        await client.post(f"/api/runs/{run_id}/cancel")
        await asyncio.sleep(0.05)


async def test_q2_cc_05_sse_replay_preserves_monotonic_ids_without_duplicates(tmp_path: Path) -> None:
    db_path = tmp_path / "cc5.db"
    repo = SQLiteRunRepository(db_path)
    await repo.initialize()
    app = create_app(
        settings_factory=lambda: Settings(_env_file=None, GEMINI_API_KEY="k", TAVILY_API_KEY="t", DATABASE_URL=str(db_path)),  # type: ignore[call-arg]
        repository=repo,
        llm_client_override=_RoutedLLMClient(),
        search_client_override=ScriptedSearchClient(lambda _q, _m: sample_sources()),
        enable_checkpointer=False,
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        run_id = (
            await client.post("/api/runs", json={"topic": "ALPHA_TOPIC SSE ordering", "content_format": "article", "target_audience": "Devs", "tone": "technical"})
        ).json()["id"]
        for _ in range(40):
            if (await client.get(f"/api/runs/{run_id}")).json()["status"] == "approved":
                break
            await asyncio.sleep(0.05)

        sse = await client.get(f"/api/runs/{run_id}/events")
        ids = [int(line.removeprefix("id: ").strip()) for line in sse.text.splitlines() if line.startswith("id: ")]
        assert len(ids) >= 6
        assert ids == sorted(ids)
        assert len(ids) == len(set(ids))
