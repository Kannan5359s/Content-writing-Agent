"""Tests for LangGraph orchestration, conditional revision routing, and loop limits."""

from __future__ import annotations

from app.graph.workflow import route_after_review
from app.schemas.domain import ResearchOutput, RunDetail, utc_now_iso
from app.agents.reviewer import compute_weighted_review
from app.services.runner import build_initial_state_from_run, execute_editorial_workflow
from tests.conftest import (
    ScriptedLLMClient,
    ScriptedSearchClient,
    sample_planner_payload,
    sample_researcher_payload,
    sample_reviewer_payload,
    sample_sources,
    sample_writer_payload,
)


async def test_workflow_approves_on_first_pass(temp_repo, event_bus) -> None:
    run = RunDetail(
        id="run_wf_pass",
        topic="Sodium-ion grid storage trade-offs",
        content_format="article",
        target_audience="Utility planners",
        tone="journalistic",
        status="queued",
        max_revisions=2,
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    llm = ScriptedLLMClient(
        [
            sample_planner_payload(),
            sample_researcher_payload(),
            sample_writer_payload(),
            sample_reviewer_payload(decision="approved", base_score=8.5),
        ]
    )
    search = ScriptedSearchClient(lambda _q, _m: sample_sources())

    final_state = await execute_editorial_workflow(
        initial_state=build_initial_state_from_run(
            run,
            max_content_length=24000,
            max_search_queries=3,
            max_results_per_query=5,
            approval_score_threshold=7.5,
        ),
        llm_client=llm,
        search_client=search,
        repository=temp_repo,
        event_bus=event_bus,
    )

    assert final_state["final_status"] == "approved"
    assert final_state["revision_count"] == 0
    assert len(final_state["drafts"]) == 1
    assert len(final_state["reviews"]) == 1
    assert [e.agent_name for e in final_state["executions"]] == [
        "planner",
        "researcher",
        "writer",
        "reviewer",
    ]


async def test_workflow_loops_writer_and_reviewer_on_needs_revision(temp_repo, event_bus) -> None:
    run = RunDetail(
        id="run_wf_rev",
        topic="Sodium-ion grid storage trade-offs",
        content_format="deep_dive",
        target_audience="Utility planners",
        tone="analytical",
        status="queued",
        max_revisions=2,
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    llm = ScriptedLLMClient(
        [
            sample_planner_payload(),
            sample_researcher_payload(),
            sample_writer_payload(title="Draft 1"),
            sample_reviewer_payload(decision="needs_revision", base_score=6.4),
            sample_writer_payload(title="Draft 2 Revised", revision_notes="Fixed unsupported timing claim."),
            sample_reviewer_payload(decision="approved", base_score=8.6),
        ]
    )
    search = ScriptedSearchClient(lambda _q, _m: sample_sources())

    final_state = await execute_editorial_workflow(
        initial_state=build_initial_state_from_run(
            run,
            max_content_length=24000,
            max_search_queries=3,
            max_results_per_query=5,
            approval_score_threshold=7.5,
        ),
        llm_client=llm,
        search_client=search,
        repository=temp_repo,
        event_bus=event_bus,
    )

    assert final_state["final_status"] == "approved"
    assert final_state["revision_count"] == 1
    assert [d.version for d in final_state["drafts"]] == [1, 2]
    assert final_state["current_draft"].title == "Draft 2 Revised"
    assert [e.agent_name for e in final_state["executions"]] == [
        "planner",
        "researcher",
        "writer",
        "reviewer",
        "writer",
        "reviewer",
    ]


async def test_workflow_stops_at_max_revisions_preventing_infinite_loops(temp_repo, event_bus) -> None:
    run = RunDetail(
        id="run_wf_cap",
        topic="Sodium-ion grid storage trade-offs",
        content_format="article",
        target_audience="Utility planners",
        tone="journalistic",
        status="queued",
        max_revisions=1,
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    # Always needs revision -> must execute initial + 1 revision cycle, then halt cleanly
    llm = ScriptedLLMClient(
        [
            sample_planner_payload(),
            sample_researcher_payload(),
            sample_writer_payload(title="Draft 1"),
            sample_reviewer_payload(decision="needs_revision", base_score=6.0),
            sample_writer_payload(title="Draft 2"),
            sample_reviewer_payload(decision="needs_revision", base_score=6.5),
        ]
    )
    search = ScriptedSearchClient(lambda _q, _m: sample_sources())

    final_state = await execute_editorial_workflow(
        initial_state=build_initial_state_from_run(
            run,
            max_content_length=24000,
            max_search_queries=3,
            max_results_per_query=5,
            approval_score_threshold=7.5,
        ),
        llm_client=llm,
        search_client=search,
        repository=temp_repo,
        event_bus=event_bus,
    )

    assert final_state["final_status"] == "completed_with_warnings"
    assert final_state["revision_count"] == 1
    assert len(final_state["drafts"]) == 2
    assert len(final_state["reviews"]) == 2


def test_route_after_review_stops_on_rejected_and_unavailable_research_ceiling() -> None:
    rejected = compute_weighted_review(
        llm_output=sample_reviewer_payload(decision="rejected", base_score=3.0),
        draft_version=1,
        research_status="complete",
        unrecognized_urls=[],
        approval_threshold=7.5,
    )
    assert route_after_review({"current_review": rejected, "revision_count": 0, "max_revisions": 2}) == "end"

    guardrail_only = compute_weighted_review(
        llm_output=sample_reviewer_payload(decision="approved", base_score=9.0),
        draft_version=1,
        research_status="unavailable",
        unrecognized_urls=[],
        approval_threshold=7.5,
    )
    assert (
        route_after_review(
            {
                "current_review": guardrail_only,
                "research": ResearchOutput(research_status="unavailable", research_summary="Down"),
                "revision_count": 0,
                "max_revisions": 2,
            }
        )
        == "end"
    )
