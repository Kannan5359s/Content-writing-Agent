"""Tests for Agent 03 — Writer citation checking, length cap, and revision feedback."""

from __future__ import annotations

from app.agents.base import RunContext
from app.agents.writer import run_writer
from app.schemas.domain import (
    PlannerOutput,
    ResearchFinding,
    ResearchOutput,
    RunDetail,
    utc_now_iso,
)
from app.agents.reviewer import compute_weighted_review
from tests.conftest import (
    ScriptedLLMClient,
    ScriptedSearchClient,
    sample_planner_payload,
    sample_reviewer_payload,
    sample_sources,
    sample_writer_payload,
)


async def test_writer_flags_unrecognized_urls_and_enforces_length_cap(temp_repo, event_bus) -> None:
    run = RunDetail(
        id="run_wr_1",
        topic="Sodium-ion grid storage",
        content_format="article",
        target_audience="Utility planners",
        tone="journalistic",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    plan = PlannerOutput(**sample_planner_payload().model_dump())
    research = ResearchOutput(
        research_status="complete",
        research_summary="Two verified sources.",
        sources=sample_sources(),
        findings=[
            ResearchFinding(
                id="f1",
                claim="Reliable low-temperature operation.",
                supporting_sources=["https://energy.example.org/sodium-ion-2026"],
                evidence_status="verified",
            )
        ],
    )

    payload = sample_writer_payload(extra_url="https://hallucinated.example/nope")
    payload.content_markdown = payload.content_markdown + ("\n\nDetailed filler sentence." * 80)

    llm = ScriptedLLMClient([payload])
    ctx = RunContext(
        run_id=run.id,
        llm_client=llm,
        search_client=ScriptedSearchClient(),
        repository=temp_repo,
        event_bus=event_bus,
    )

    out = await run_writer(
        {
            "run_id": run.id,
            "topic": run.topic,
            "content_format": "article",
            "target_audience": "Utility planners",
            "tone": "journalistic",
            "plan": plan,
            "research": research,
            "max_content_length": 700,
            "draft_sequence": 0,
            "revision_count": 0,
        },
        ctx,
    )

    draft = out["current_draft"]
    assert draft.version == 1
    assert draft.truncated is True
    assert "https://hallucinated.example/nope" in draft.unrecognized_urls
    assert "https://energy.example.org/sodium-ion-2026" in draft.cited_source_urls
    assert out["revision_count"] == 0


async def test_writer_passes_reviewer_feedback_on_revision(temp_repo, event_bus) -> None:
    run = RunDetail(
        id="run_wr_rev",
        topic="Sodium-ion grid storage",
        content_format="briefing",
        target_audience="Executives",
        tone="analytical",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    plan = PlannerOutput(**sample_planner_payload().model_dump())
    research = ResearchOutput(
        research_status="complete",
        research_summary="Summary.",
        sources=sample_sources(),
        findings=[],
    )
    prev_draft_payload = sample_writer_payload()
    from app.schemas.domain import DraftVersion

    prev_draft = DraftVersion(
        version=1,
        title=prev_draft_payload.title,
        subtitle=prev_draft_payload.subtitle,
        content_markdown=prev_draft_payload.content_markdown,
        word_count=120,
        character_count=len(prev_draft_payload.content_markdown),
    )
    prev_review = compute_weighted_review(
        llm_output=sample_reviewer_payload(decision="needs_revision", base_score=6.8),
        draft_version=1,
        research_status="complete",
        unrecognized_urls=[],
        approval_threshold=7.5,
    )

    llm = ScriptedLLMClient(
        [sample_writer_payload(title="Revised Briefing", revision_notes="Tightened timeline caveats.")]
    )
    ctx = RunContext(
        run_id=run.id,
        llm_client=llm,
        search_client=ScriptedSearchClient(),
        repository=temp_repo,
        event_bus=event_bus,
    )

    out = await run_writer(
        {
            "run_id": run.id,
            "topic": run.topic,
            "content_format": "briefing",
            "target_audience": "Executives",
            "tone": "analytical",
            "plan": plan,
            "research": research,
            "current_draft": prev_draft,
            "current_review": prev_review,
            "draft_sequence": 1,
            "revision_count": 0,
            "max_content_length": 24000,
        },
        ctx,
    )

    assert out["current_draft"].version == 2
    assert out["revision_count"] == 1
    assert "REVISION ASSIGNMENT" in llm.calls[0]["prompt"]
    assert "Tighten claims around pilot scale-up timelines." in llm.calls[0]["prompt"]
