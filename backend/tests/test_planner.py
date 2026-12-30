"""Tests for Agent 01 — Planner."""

from __future__ import annotations

import pytest

from app.agents.base import RunContext
from app.agents.planner import run_planner
from app.schemas.domain import RunDetail, utc_now_iso
from tests.conftest import ScriptedLLMClient, ScriptedSearchClient, sample_planner_payload


async def test_planner_produces_validated_output_and_caps_queries(temp_repo, event_bus) -> None:
    run = RunDetail(
        id="run_plan_1",
        topic="Grid-scale sodium-ion batteries for municipal utilities",
        content_format="deep_dive",
        target_audience="Utility engineers",
        tone="analytical",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    llm = ScriptedLLMClient([sample_planner_payload(num_questions=6)])
    ctx = RunContext(
        run_id=run.id,
        llm_client=llm,
        search_client=ScriptedSearchClient(),
        repository=temp_repo,
        event_bus=event_bus,
    )

    result = await run_planner(
        {
            "run_id": run.id,
            "topic": run.topic,
            "content_format": run.content_format,
            "target_audience": run.target_audience,
            "tone": run.tone,
            "additional_instructions": "Focus on winter resilience.",
            "max_search_queries": 3,
        },
        ctx,
    )

    plan = result["plan"]
    assert plan.queries_capped is True
    assert len(plan.research_questions) == 3
    assert len(plan.outline) == 3
    assert "winter resilience" in llm.calls[0]["prompt"]

    persisted = await temp_repo.get_run(run.id)
    assert persisted is not None
    assert persisted.plan is not None
    assert len(persisted.executions) == 1
    assert persisted.executions[0].agent_name == "planner"
    assert persisted.executions[0].status == "completed"


async def test_planner_rejects_invalid_model_output(temp_repo, event_bus) -> None:
    run = RunDetail(
        id="run_plan_bad",
        topic="Invalid plan payload test",
        content_format="article",
        target_audience="Readers",
        tone="journalistic",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    # Missing required outline & research questions
    llm = ScriptedLLMClient([{"objective": "too short"}])
    ctx = RunContext(
        run_id=run.id,
        llm_client=llm,
        search_client=ScriptedSearchClient(),
        repository=temp_repo,
        event_bus=event_bus,
    )

    with pytest.raises(Exception):
        await run_planner(
            {
                "run_id": run.id,
                "topic": run.topic,
                "content_format": "article",
                "target_audience": "Readers",
                "tone": "journalistic",
                "max_search_queries": 3,
            },
            ctx,
        )

    persisted = await temp_repo.get_run(run.id)
    assert persisted is not None
    assert persisted.executions[0].status == "failed"
    assert persisted.executions[0].error_message is not None
