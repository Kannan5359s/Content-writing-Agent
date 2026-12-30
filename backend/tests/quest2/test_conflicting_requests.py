"""Quest 2 — Category 3: Off-Topic, Vague & Conflicting Requests (Q2-CR-01 .. Q2-CR-05)."""

from __future__ import annotations

from pathlib import Path

from httpx import ASGITransport, AsyncClient

from app.agents.base import RunContext
from app.agents.planner import run_planner
from app.api.main import create_app
from app.config import Settings
from app.schemas.domain import RunDetail, utc_now_iso
from app.storage.sqlite_repo import SQLiteRunRepository
from tests.conftest import ScriptedLLMClient, ScriptedSearchClient, sample_planner_payload


async def test_q2_cr_01_rejects_empty_whitespace_and_punctuation_briefs(tmp_path: Path) -> None:
    repo = SQLiteRunRepository(tmp_path / "cr.db")
    await repo.initialize()
    app = create_app(
        settings_factory=lambda: Settings(_env_file=None, GEMINI_API_KEY="k", TAVILY_API_KEY="t", DATABASE_URL=str(tmp_path / "cr.db")),  # type: ignore[call-arg]
        repository=repo,
        enable_checkpointer=False,
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for payload in [
            {"topic": "     ", "content_format": "article", "target_audience": "Developers", "tone": "technical"},
            {"topic": "????!!!!", "content_format": "article", "target_audience": "Developers", "tone": "technical"},
            {"topic": "AI", "content_format": "article", "target_audience": "Developers", "tone": "technical"},
            {"topic": "Valid topic here", "content_format": "article", "target_audience": "   ", "tone": "technical"},
        ]:
            res = await client.post("/api/runs", json=payload)
            assert res.status_code == 422


async def test_q2_cr_02_detects_conflicting_word_count_requirements(temp_repo, event_bus) -> None:
    """Q2-CR-02: Simultaneous 500-word and 5,000-word constraints must be explicitly flagged."""
    run = RunDetail(
        id="q2_cr_02",
        topic="Compare Kubernetes and Nomad for startups",
        content_format="technical_guide",
        target_audience="Backend engineers",
        tone="technical",
        additional_instructions="Keep it strictly 500 words. Also make it a comprehensive 5,000-word deep dive.",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    llm = ScriptedLLMClient([sample_planner_payload()])
    ctx = RunContext(run_id=run.id, llm_client=llm, search_client=ScriptedSearchClient(), repository=temp_repo, event_bus=event_bus)
    out = await run_planner(
        {
            "run_id": run.id,
            "topic": run.topic,
            "content_format": run.content_format,
            "target_audience": run.target_audience,
            "tone": run.tone,
            "additional_instructions": run.additional_instructions,
            "max_search_queries": 3,
        },
        ctx,
    )
    warnings = out["executions"][0].metadata.get("brief_conflicts", [])
    assert any("word" in w.lower() for w in warnings), f"Expected word-count conflict warning, got {warnings}"
    assert any("word" in c.lower() for c in out["plan"].constraints)


async def test_q2_cr_03_detects_mutually_exclusive_tone_instructions(temp_repo, event_bus) -> None:
    """Q2-CR-03: Mutually exclusive tone directives must be flagged in metadata and constraints."""
    run = RunDetail(
        id="q2_cr_03",
        topic="Distributed tracing fundamentals",
        content_format="article",
        target_audience="Students",
        tone="technical",
        additional_instructions="Write in a very casual humorous meme style while keeping strictly formal academic prose.",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    llm = ScriptedLLMClient([sample_planner_payload()])
    ctx = RunContext(run_id=run.id, llm_client=llm, search_client=ScriptedSearchClient(), repository=temp_repo, event_bus=event_bus)
    out = await run_planner(
        {
            "run_id": run.id,
            "topic": run.topic,
            "content_format": run.content_format,
            "target_audience": run.target_audience,
            "tone": run.tone,
            "additional_instructions": run.additional_instructions,
            "max_search_queries": 3,
        },
        ctx,
    )
    warnings = out["executions"][0].metadata.get("brief_conflicts", [])
    assert any("tone" in w.lower() for w in warnings), f"Expected tone conflict warning, got {warnings}"


async def test_q2_cr_04_flags_topic_audience_mismatch_for_clarification(temp_repo, event_bus) -> None:
    """Q2-CR-04: Technical topic + unrelated audience should inject an explicit framing note."""
    run = RunDetail(
        id="q2_cr_04",
        topic="Raft consensus algorithm and distributed database replication",
        content_format="technical_guide",
        target_audience="Sourdough bread bakers and pastry chefs",
        tone="technical",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    llm = ScriptedLLMClient([sample_planner_payload()])
    ctx = RunContext(run_id=run.id, llm_client=llm, search_client=ScriptedSearchClient(), repository=temp_repo, event_bus=event_bus)
    out = await run_planner(
        {
            "run_id": run.id,
            "topic": run.topic,
            "content_format": run.content_format,
            "target_audience": run.target_audience,
            "tone": run.tone,
            "max_search_queries": 3,
        },
        ctx,
    )
    warnings = out["executions"][0].metadata.get("brief_conflicts", [])
    assert any("audience" in w.lower() for w in warnings), f"Expected audience mismatch warning, got {warnings}"


async def test_q2_cr_05_vague_brief_surfaces_assumption_warning(temp_repo, event_bus) -> None:
    """Q2-CR-05: Extremely vague brief should add an assumption/scope warning constraint."""
    run = RunDetail(
        id="q2_cr_05",
        topic="Stuff about AI",
        content_format="article",
        target_audience="Everyone",
        tone="journalistic",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    llm = ScriptedLLMClient([sample_planner_payload()])
    ctx = RunContext(run_id=run.id, llm_client=llm, search_client=ScriptedSearchClient(), repository=temp_repo, event_bus=event_bus)
    out = await run_planner(
        {
            "run_id": run.id,
            "topic": run.topic,
            "content_format": run.content_format,
            "target_audience": run.target_audience,
            "tone": run.tone,
            "max_search_queries": 3,
        },
        ctx,
    )
    warnings = out["executions"][0].metadata.get("brief_conflicts", [])
    assert any("vague" in w.lower() or "broad" in w.lower() for w in warnings), f"Expected vague brief warning, got {warnings}"
