"""Tests for Agent 04 — Reviewer deterministic scoring & guardrails."""

from __future__ import annotations

from app.agents.reviewer import compute_weighted_review
from tests.conftest import sample_reviewer_payload


def test_reviewer_computes_exact_weighted_score_and_approves_valid_draft() -> None:
    report = compute_weighted_review(
        llm_output=sample_reviewer_payload(decision="approved", base_score=8.5, factual_score=9.0),
        draft_version=1,
        research_status="complete",
        unrecognized_urls=[],
        approval_threshold=7.5,
    )
    # 9.0*0.30 + 8.5*0.70 = 2.70 + 5.95 = 8.65
    assert report.overall_score == 8.65
    assert report.decision == "approved"
    assert report.guardrail_overrides == []


def test_reviewer_cannot_approve_when_research_is_unavailable() -> None:
    report = compute_weighted_review(
        llm_output=sample_reviewer_payload(decision="approved", base_score=9.2, factual_score=9.5),
        draft_version=1,
        research_status="unavailable",
        unrecognized_urls=[],
        approval_threshold=7.5,
    )
    fg = next(c for c in report.criteria_scores if c.criterion == "factual_grounding")
    assert fg.score == 5.0
    assert report.decision == "needs_revision"
    assert report.llm_raw_decision == "approved"
    assert len(report.guardrail_overrides) >= 2


def test_reviewer_blocks_approval_for_unrecognized_urls() -> None:
    report = compute_weighted_review(
        llm_output=sample_reviewer_payload(decision="approved", base_score=9.0),
        draft_version=1,
        research_status="complete",
        unrecognized_urls=["https://fabricated.example.com/fake"],
        approval_threshold=7.5,
    )
    si = next(c for c in report.criteria_scores if c.criterion == "source_integrity")
    assert si.score == 4.0
    assert report.decision == "needs_revision"
    assert any("unrecognized URL" in note for note in report.guardrail_overrides)


def test_reviewer_blocks_approval_for_high_severity_unsupported_claim() -> None:
    report = compute_weighted_review(
        llm_output=sample_reviewer_payload(
            decision="approved",
            base_score=8.5,
            unsupported_claims=[
                {
                    "claim": "Sodium-ion costs dropped 67% globally in Q1 2026.",
                    "verdict": "unsupported",
                    "severity": "high",
                    "evidence_reference": "None",
                    "explanation": "No retrieved source supports a 67% figure.",
                }
            ],
        ),
        draft_version=1,
        research_status="complete",
        unrecognized_urls=[],
        approval_threshold=7.5,
    )
    assert report.decision == "needs_revision"
    assert any("high-severity" in note for note in report.guardrail_overrides)


def test_reviewer_enforces_approval_threshold() -> None:
    report = compute_weighted_review(
        llm_output=sample_reviewer_payload(decision="approved", base_score=7.0, factual_score=7.2),
        draft_version=1,
        research_status="complete",
        unrecognized_urls=[],
        approval_threshold=7.5,
    )
    assert report.overall_score < 7.5
    assert report.decision == "needs_revision"
