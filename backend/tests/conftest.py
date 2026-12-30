"""Shared fixtures and strictly test-only fake model/search clients."""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any, Callable, TypeVar

import pytest
from pydantic import BaseModel

from app.config import Settings
from app.schemas.domain import (
    CriterionScoreLLM,
    OutlineSection,
    PlannerLLMOutput,
    ResearchFindingLLM,
    ResearchQuestion,
    ResearchSource,
    ResearcherLLMOutput,
    ReviewerLLMOutput,
    WriterLLMOutput,
)
from app.services.events import EventBus
from app.services.llm_client import LLMResponseMeta
from app.storage.sqlite_repo import SQLiteRunRepository


T = TypeVar("T", bound=BaseModel)


class ScriptedLLMClient:
    """Test-only LLM client returning queued Pydantic responses or raising queued exceptions."""

    def __init__(self, responses: list[Any] | None = None, model_name: str = "test-gemini-model") -> None:
        self.model_name = model_name
        self._queue: deque[Any] = deque(responses or [])
        self.calls: list[dict[str, Any]] = []

    def push(self, item: Any) -> None:
        self._queue.append(item)

    async def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: type[T],
        temperature: float = 0.2,
    ) -> tuple[T, LLMResponseMeta]:
        self.calls.append(
            {
                "system_instruction": system_instruction,
                "prompt": prompt,
                "response_schema": response_schema,
                "temperature": temperature,
            }
        )
        if not self._queue:
            raise AssertionError(f"Unexpected LLM call for {response_schema.__name__}")
        item = self._queue.popleft()
        if isinstance(item, Exception):
            raise item
        if callable(item):
            item = item(prompt, response_schema)
        validated = response_schema.model_validate(item)
        return validated, LLMResponseMeta(
            model_used=self.model_name,
            attempts=1,
            prompt_tokens=120,
            completion_tokens=80,
        )


class ScriptedSearchClient:
    """Test-only search provider returning configured sources or raising configured failures."""

    def __init__(
        self,
        handler: Callable[[str, int], list[ResearchSource]] | dict[str, list[ResearchSource] | Exception] | None = None,
    ) -> None:
        self.handler = handler
        self.queries: list[str] = []

    async def search(self, query: str, *, max_results: int = 5) -> list[ResearchSource]:
        self.queries.append(query)
        if self.handler is None:
            return []
        if callable(self.handler):
            res = self.handler(query, max_results)
            if isinstance(res, Exception):
                raise res
            return res
        value = self.handler.get(query, self.handler.get("*", []))
        if isinstance(value, Exception):
            raise value
        return list(value)[:max_results]


def sample_planner_payload(num_questions: int = 3) -> PlannerLLMOutput:
    return PlannerLLMOutput(
        objective="Explain sodium-ion battery trade-offs for municipal grid storage planners.",
        audience_profile="Municipal utility engineers seeking practical cost and safety comparisons.",
        editorial_angle="Compare sodium-ion against LFP on cycle life, cold weather, and supply chain risk.",
        key_takeaways=[
            "Sodium-ion reduces lithium and cobalt exposure.",
            "Lower energy density favors stationary over mobile applications.",
        ],
        outline=[
            OutlineSection(
                heading="Why Utilities Are Evaluating Sodium-Ion",
                purpose="Frame the supply-chain motivation.",
                key_points=["Material abundance", "Price volatility of lithium"],
                target_words=220,
            ),
            OutlineSection(
                heading="Performance Trade-Offs vs LFP",
                purpose="Compare technical metrics grounded in evidence.",
                key_points=["Energy density", "Temperature tolerance"],
                target_words=320,
            ),
            OutlineSection(
                heading="Procurement Readiness",
                purpose="Summarize deployment maturity and open risks.",
                key_points=["Commercial pilots", "Standardization gaps"],
                target_words=240,
            ),
        ],
        research_questions=[
            ResearchQuestion(
                question=f"What is verified fact #{i + 1} about sodium-ion grid storage?",
                search_query=f"sodium-ion grid battery query {i + 1}",
                priority="high" if i < 2 else "medium",
                rationale="Required for objective comparison.",
            )
            for i in range(num_questions)
        ],
        constraints=["Do not invent cost-per-kWh figures not in retrieved sources."],
        recommended_word_count=850,
    )


def sample_sources() -> list[ResearchSource]:
    return [
        ResearchSource(
            url="https://energy.example.org/sodium-ion-2026",
            title="Sodium-Ion Grid Storage Assessment",
            domain="energy.example.org",
            snippet="Pilot deployments indicate sodium-ion cells operate reliably at low temperatures while carrying lower gravimetric energy density than LFP.",
            query="sodium-ion grid battery query 1",
            published_date="2026-03-10",
            score=0.92,
        ),
        ResearchSource(
            url="https://gridreview.example.com/lfp-vs-na",
            title="Comparing LFP and Sodium-Ion Supply Chains",
            domain="gridreview.example.com",
            snippet="Sodium carbonate feedstocks are geographically broader than lithium deposits, though commercial scale-up remains earlier than LFP.",
            query="sodium-ion grid battery query 2",
            published_date="2026-01-18",
            score=0.88,
        ),
    ]


def sample_researcher_payload(extra_hallucinated_url: str | None = None) -> ResearcherLLMOutput:
    urls_1 = ["https://energy.example.org/sodium-ion-2026"]
    if extra_hallucinated_url:
        urls_1.append(extra_hallucinated_url)
    return ResearcherLLMOutput(
        research_summary="Retrieved two credible assessments outlining temperature performance, density trade-offs, and supply-chain maturity.",
        findings=[
            ResearchFindingLLM(
                claim="Sodium-ion cells maintain reliable low-temperature operation but have lower gravimetric energy density than LFP.",
                supporting_urls=urls_1,
                evidence_status="verified",
                excerpt_note="Directly reported in 2026 grid storage assessment.",
                question_addressed="Performance trade-offs vs LFP",
            ),
            ResearchFindingLLM(
                claim="Sodium feedstocks are more broadly distributed than lithium, though commercial maturity trails LFP.",
                supporting_urls=["https://gridreview.example.com/lfp-vs-na"],
                evidence_status="partially_verified",
                excerpt_note="Qualitative assessment; exact cost gap not published.",
                question_addressed="Supply chain readiness",
            ),
        ],
        gaps_and_uncertainties=["Long-term 15-year field degradation data remains limited."],
    )


def sample_writer_payload(
    *,
    title: str = "Sodium-Ion Comes to the Municipal Grid",
    extra_url: str | None = None,
    revision_notes: str = "Initial draft grounded in retrieved assessments.",
) -> WriterLLMOutput:
    extra_link = f" See also [Unverified Link]({extra_url})." if extra_url else ""
    body = (
        "Municipal planners evaluating stationary storage are taking a closer look at sodium-ion chemistry. "
        "According to the [Sodium-Ion Grid Storage Assessment](https://energy.example.org/sodium-ion-2026), "
        "pilot deployments demonstrate reliable low-temperature operation despite lower gravimetric energy density than LFP.\n\n"
        "## Supply Chain Context\n\n"
        "Reporting in [Comparing LFP and Sodium-Ion Supply Chains](https://gridreview.example.com/lfp-vs-na) "
        "notes that sodium carbonate feedstocks are more geographically dispersed than lithium, though commercial manufacturing "
        f"remains at an earlier stage than mature LFP lines.{extra_link}\n\n"
        "## Open Questions\n\n"
        "Long-term 15-year field degradation data remains limited, so utilities should weigh pilot timelines carefully."
    )
    return WriterLLMOutput(
        title=title,
        subtitle="Where sodium-ion complements LFP — and where evidence is still thin.",
        content_markdown=body,
        sections_covered=["Why Utilities Are Evaluating Sodium-Ion", "Performance Trade-Offs vs LFP", "Procurement Readiness"],
        cited_source_urls=[
            "https://energy.example.org/sodium-ion-2026",
            "https://gridreview.example.com/lfp-vs-na",
        ]
        + ([extra_url] if extra_url else []),
        revision_notes=revision_notes,
    )


def sample_reviewer_payload(
    *,
    decision: str = "approved",
    base_score: float = 8.4,
    factual_score: float | None = None,
    unsupported_claims: list[dict] | None = None,
) -> ReviewerLLMOutput:
    fg = factual_score if factual_score is not None else base_score
    return ReviewerLLMOutput(
        decision=decision,  # type: ignore[arg-type]
        criteria_scores=[
            CriterionScoreLLM(criterion="factual_grounding", score=fg, rationale="Claims align directly with retrieved excerpts."),
            CriterionScoreLLM(criterion="source_integrity", score=base_score, rationale="All inline URLs match retrieved search sources."),
            CriterionScoreLLM(criterion="structure_and_flow", score=base_score, rationale="Clear editorial arc and subheadings."),
            CriterionScoreLLM(criterion="clarity_and_style", score=base_score, rationale="Crisp, restrained, non-promotional prose."),
            CriterionScoreLLM(criterion="audience_relevance", score=base_score, rationale="Well calibrated for utility planners."),
            CriterionScoreLLM(criterion="format_compliance", score=base_score, rationale="Follows feature article structure cleanly."),
        ],
        unsupported_claims=unsupported_claims or [],
        grammar_and_clarity_issues=[],
        corrections=[] if decision == "approved" else ["Tighten claims around pilot scale-up timelines."],
        summary="Draft faithfully reflects retrieved evidence and explicitly notes remaining data gaps.",
        approval_rationale="Ready for publication." if decision == "approved" else "",
    )


@pytest.fixture
async def temp_repo(tmp_path: Path) -> SQLiteRunRepository:
    repo = SQLiteRunRepository(tmp_path / "test_contentflow.db")
    await repo.initialize()
    return repo


@pytest.fixture
def event_bus() -> EventBus:
    return EventBus()


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        GEMINI_API_KEY="test-gemini-key",
        TAVILY_API_KEY="test-tavily-key",
        DATABASE_URL=str(tmp_path / "app.db"),
        CHECKPOINT_DB_PATH=str(tmp_path / "ckpt.sqlite"),
        MAX_REVISIONS=2,
        MAX_SEARCH_QUERIES=4,
        APPROVAL_SCORE_THRESHOLD=7.5,
    )
