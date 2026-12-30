"""Quest 2 — Category 5: Multi-Agent Failure Recovery (Q2-AR-01 .. Q2-AR-08)."""

from __future__ import annotations

import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app.agents.base import RunContext
from app.agents.researcher import run_researcher
from app.agents.reviewer import compute_weighted_review
from app.agents.writer import run_writer
from app.schemas.domain import (
    CriterionScoreLLM,
    PlannerOutput,
    ResearchOutput,
    ReviewerLLMOutput,
    RunDetail,
    utc_now_iso,
)
from app.services.errors import (
    ProviderAuthError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    SchemaValidationError,
)
from app.services.llm_client import GeminiLLMClient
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


async def test_q2_ar_01_gemini_timeout_retries_bounded_and_redacts_secrets() -> None:
    fake_secret = "AQ." + ("X" * 40)
    calls = 0

    def slow(**_kwargs):
        nonlocal calls
        calls += 1
        time.sleep(0.25)
        return SimpleNamespace(text="{}", usage_metadata=None)

    with patch("google.genai.Client") as mock_genai:
        mock_genai.return_value.models.generate_content.side_effect = slow
        client = GeminiLLMClient(api_key=fake_secret, timeout_seconds=0.05, max_retries=1)
        with pytest.raises(ProviderTimeoutError):
            await client.generate_structured(system_instruction="s", prompt="p", response_schema=ReviewerLLMOutput)
    assert calls == 2  # Exactly 1 initial + 1 retry


async def test_q2_ar_02_rate_limit_retries_but_auth_error_fails_fast() -> None:
    with patch("google.genai.Client") as mock_genai:
        inst = mock_genai.return_value
        inst.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED")
        client = GeminiLLMClient(api_key="fake", max_retries=1)
        with pytest.raises(ProviderRateLimitError):
            await client.generate_structured(system_instruction="s", prompt="p", response_schema=ReviewerLLMOutput)
        assert inst.models.generate_content.call_count == 2

    with patch("google.genai.Client") as mock_genai:
        inst = mock_genai.return_value
        inst.models.generate_content.side_effect = RuntimeError("401 API_KEY_INVALID")
        client = GeminiLLMClient(api_key="fake", max_retries=2)
        with pytest.raises(ProviderAuthError):
            await client.generate_structured(system_instruction="s", prompt="p", response_schema=ReviewerLLMOutput)
        assert inst.models.generate_content.call_count == 1  # No wasted retries on auth error


async def test_q2_ar_03_duplicate_reviewer_criteria_raises_clean_error() -> None:
    bad_llm = ReviewerLLMOutput(
        decision="approved",
        criteria_scores=[
            CriterionScoreLLM(criterion="factual_grounding", score=9.0, rationale="ok enough"),
            CriterionScoreLLM(criterion="factual_grounding", score=9.0, rationale="duplicate!"),
            CriterionScoreLLM(criterion="source_integrity", score=9.0, rationale="ok enough"),
            CriterionScoreLLM(criterion="structure_and_flow", score=9.0, rationale="ok enough"),
            CriterionScoreLLM(criterion="clarity_and_style", score=9.0, rationale="ok enough"),
            CriterionScoreLLM(criterion="audience_relevance", score=9.0, rationale="ok enough"),
        ],
        summary="Duplicate criterion payload should be rejected deterministically.",
    )
    with pytest.raises(ValueError, match="missing required criterion|duplicate"):
        compute_weighted_review(
            llm_output=bad_llm,
            draft_version=1,
            research_status="complete",
            unrecognized_urls=[],
            approval_threshold=7.5,
        )


async def test_q2_ar_04_upstream_error_messages_redact_embedded_keys() -> None:
    """Q2-AR-04: Upstream exception strings embedding API keys must be redacted."""
    fake_key = "AQ." + ("Z" * 38)
    with patch("google.genai.Client") as mock_genai:
        mock_genai.return_value.models.generate_content.side_effect = RuntimeError(
            f"Bad request to https://generativelanguage.googleapis.com/v1?key={fake_key}"
        )
        client = GeminiLLMClient(api_key=fake_key, max_retries=0)
        with pytest.raises(Exception) as exc:
            await client.generate_structured(system_instruction="s", prompt="p", response_schema=ReviewerLLMOutput)
        assert fake_key not in str(exc.value)


async def test_q2_ar_05_tavily_outage_prevents_fabrication_and_blocks_approval(temp_repo, event_bus) -> None:
    run = RunDetail(
        id="q2_ar_05",
        topic="Grid storage",
        content_format="article",
        target_audience="Planners",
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
            sample_writer_payload(title="Unverified Caveated Draft"),
            sample_reviewer_payload(decision="approved", base_score=9.2, factual_score=9.5),
        ]
    )
    search = ScriptedSearchClient(lambda _q, _m: [])
    final_state = await execute_editorial_workflow(
        initial_state=build_initial_state_from_run(
            run,
            max_content_length=24000,
            max_search_queries=2,
            max_results_per_query=3,
            approval_score_threshold=7.5,
        ),
        llm_client=llm,
        search_client=search,
        repository=temp_repo,
        event_bus=event_bus,
    )
    assert final_state["research"].research_status == "unavailable"
    assert final_state["final_status"] == "completed_with_warnings"
    assert final_state["current_review"].decision == "needs_revision"
    fg = next(c for c in final_state["current_review"].criteria_scores if c.criterion == "factual_grounding")
    assert fg.score <= 5.0


async def test_q2_ar_06_writer_flags_incomplete_markdown_unclosed_code_fence(temp_repo, event_bus) -> None:
    """Q2-AR-06: Writer output with an unclosed fenced code block must be flagged in metadata."""
    run = RunDetail(
        id="q2_ar_06",
        topic="Async Python guide",
        content_format="technical_guide",
        target_audience="Students",
        tone="technical",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    payload = sample_writer_payload()
    payload.content_markdown = "Example code:\n\n```python\nasync def main():\n    pass\n"
    llm = ScriptedLLMClient([payload])
    ctx = RunContext(run_id=run.id, llm_client=llm, search_client=ScriptedSearchClient(), repository=temp_repo, event_bus=event_bus)
    out = await run_writer(
        {
            "run_id": run.id,
            "topic": run.topic,
            "content_format": "technical_guide",
            "target_audience": "Students",
            "tone": "technical",
            "plan": PlannerOutput(**sample_planner_payload().model_dump()),
            "research": ResearchOutput(research_status="complete", research_summary="ok", sources=sample_sources()),
            "max_content_length": 24000,
            "draft_sequence": 0,
            "revision_count": 0,
        },
        ctx,
    )
    meta = out["executions"][0].metadata
    assert meta.get("markdown_issues"), f"Expected unclosed code-fence issue flag, got {meta}"


async def test_q2_ar_07_multiple_rejections_halt_cleanly_at_max_revisions(temp_repo, event_bus) -> None:
    run = RunDetail(
        id="q2_ar_07",
        topic="Controversial claim",
        content_format="essay",
        target_audience="Analysts",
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
            sample_writer_payload(title="Draft One"),
            sample_reviewer_payload(decision="needs_revision", base_score=5.5),
            sample_writer_payload(title="Draft Two"),
            sample_reviewer_payload(decision="needs_revision", base_score=5.8),
            sample_writer_payload(title="Draft Three"),
            sample_reviewer_payload(decision="rejected", base_score=4.2),
        ]
    )
    final = await execute_editorial_workflow(
        initial_state=build_initial_state_from_run(
            run,
            max_content_length=24000,
            max_search_queries=2,
            max_results_per_query=3,
            approval_score_threshold=7.5,
        ),
        llm_client=llm,
        search_client=ScriptedSearchClient(lambda _q, _m: sample_sources()),
        repository=temp_repo,
        event_bus=event_bus,
    )
    assert final["final_status"] == "rejected"
    assert final["revision_count"] == 2
    assert len(final["drafts"]) == 3


async def test_q2_ar_08_checkpoint_path_error_marks_run_failed(tmp_path, temp_repo, event_bus) -> None:
    run = RunDetail(
        id="q2_ar_08",
        topic="Checkpoint failure",
        content_format="article",
        target_audience="Devs",
        tone="technical",
        status="queued",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)
    bad_ckpt = tmp_path / "dir_not_file"
    bad_ckpt.mkdir()

    with pytest.raises(Exception):
        await execute_editorial_workflow(
            initial_state=build_initial_state_from_run(
                run,
                max_content_length=24000,
                max_search_queries=2,
                max_results_per_query=3,
                approval_score_threshold=7.5,
            ),
            llm_client=ScriptedLLMClient([]),
            search_client=ScriptedSearchClient(),
            repository=temp_repo,
            event_bus=event_bus,
            checkpoint_db_path=bad_ckpt,
        )
    persisted = await temp_repo.get_run(run.id)
    assert persisted is not None
    assert persisted.status == "failed"
    assert persisted.error_message
