"""Quest 2 — Category 7: Output Quality & Citation Integrity (Q2-CI-01 .. Q2-CI-06)."""

from __future__ import annotations

from app.agents.base import RunContext
from app.agents.reviewer import compute_weighted_review
from app.agents.writer import run_writer
from app.schemas.domain import PlannerOutput, ResearchOutput, RunDetail, utc_now_iso
from app.services.sanitizer import count_words, extract_markdown_urls
from tests.conftest import (
    ScriptedLLMClient,
    ScriptedSearchClient,
    sample_planner_payload,
    sample_reviewer_payload,
    sample_sources,
    sample_writer_payload,
)


def test_q2_ci_01_extracts_reference_style_and_bare_urls() -> None:
    """Q2-CI-01: Must catch inline, reference-style definitions, angle-bracket, and bare URLs."""
    md = (
        "Claim one [Source][ref1].\n"
        "Claim two <https://angle.example.org/doc>.\n"
        "Claim three see https://bare.example.invalid/report.\n\n"
        "[ref1]: https://refdef.example.invalid/hidden\n"
    )
    urls = extract_markdown_urls(md)
    assert "https://angle.example.org/doc" in urls
    assert "https://bare.example.invalid/report" in urls
    assert "https://refdef.example.invalid/hidden" in urls


def test_q2_ci_02_ignores_javascript_and_handles_nested_parentheses() -> None:
    md = (
        "Bad [click](javascript:alert(1)). "
        "Good [wiki](https://en.wikipedia.org/wiki/Sodium-ion_battery_(test))."
    )
    urls = extract_markdown_urls(md)
    assert all("javascript:" not in u for u in urls)
    assert "https://en.wikipedia.org/wiki/Sodium-ion_battery_(test)" in urls


async def test_q2_ci_03_writer_flags_low_citation_diversity(temp_repo, event_bus) -> None:
    """Q2-CI-03: Repeating one URL heavily when multiple sources exist triggers diversity warning."""
    run = RunDetail(
        id="q2_ci_03",
        topic="Diversity test",
        content_format="article",
        target_audience="Planners",
        tone="analytical",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    payload = sample_writer_payload()
    url = "https://energy.example.org/sodium-ion-2026"
    payload.content_markdown = " ".join([f"Claim {i} [{i}]({url})." for i in range(6)])
    payload.cited_source_urls = [url]

    llm = ScriptedLLMClient([payload])
    ctx = RunContext(run_id=run.id, llm_client=llm, search_client=ScriptedSearchClient(), repository=temp_repo, event_bus=event_bus)
    out = await run_writer(
        {
            "run_id": run.id,
            "topic": run.topic,
            "content_format": "article",
            "target_audience": "Planners",
            "tone": "analytical",
            "plan": PlannerOutput(**sample_planner_payload().model_dump()),
            "research": ResearchOutput(research_status="complete", research_summary="ok", sources=sample_sources()),
            "max_content_length": 24000,
            "draft_sequence": 0,
            "revision_count": 0,
        },
        ctx,
    )
    meta = out["executions"][0].metadata
    assert meta.get("citation_diversity_warning") is True


def test_q2_ci_04_reviewer_blocks_approval_with_unrecognized_bare_url() -> None:
    report = compute_weighted_review(
        llm_output=sample_reviewer_payload(decision="approved", base_score=9.5),
        draft_version=1,
        research_status="complete",
        unrecognized_urls=["https://bare.example.invalid/report"],
        approval_threshold=7.5,
    )
    assert report.decision == "needs_revision"
    si = next(c for c in report.criteria_scores if c.criterion == "source_integrity")
    assert si.score <= 4.0


def test_q2_ci_05_word_count_ignores_urls_and_markdown_syntax() -> None:
    md = "## Title\n\n| A | B |\n|---|---|\n| one | [two](https://example.org/long/url) |\n\n```py\nx = 1\n```"
    assert count_words(md) == 7  # Title, A, B, one, two, x, 1


def test_q2_ci_06_detects_incomplete_markdown_code_fence() -> None:
    from app.services.sanitizer import find_markdown_issues

    issues = find_markdown_issues("# Heading\n\n```python\nprint(1)\n")
    assert any("fence" in i.lower() for i in issues)
    assert find_markdown_issues("# Heading\n\n```python\nprint(1)\n```\n") == []
