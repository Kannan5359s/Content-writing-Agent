"""Strongly typed Pydantic schemas for requests, agents, and persisted runs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


ContentFormat = Literal[
    "article",
    "deep_dive",
    "briefing",
    "newsletter",
    "essay",
    "technical_guide",
    "thread_script",
]

ContentTone = Literal[
    "analytical",
    "authoritative",
    "journalistic",
    "conversational",
    "technical",
    "editorial_opinion",
]

AgentName = Literal["planner", "researcher", "writer", "reviewer"]

ExecutionStatus = Literal[
    "pending",
    "running",
    "completed",
    "failed",
    "skipped",
    "degraded",
]

RunStatus = Literal[
    "queued",
    "running",
    "approved",
    "completed_with_warnings",
    "rejected",
    "failed",
    "cancelled",
]

EvidenceStatus = Literal["verified", "partially_verified", "uncertain", "conflicting"]

ResearchStatus = Literal["complete", "partial", "unavailable"]

ReviewDecision = Literal["approved", "needs_revision", "rejected"]

ClaimVerdict = Literal["supported", "partially_supported", "unsupported"]

ClaimSeverity = Literal["low", "medium", "high"]


def utc_now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def new_id(prefix: str = "run") -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


# ==============================================================================
# API Request Schemas
# ==============================================================================


class CreateRunRequest(BaseModel):
    """User assignment brief submitted from the editorial workspace."""

    model_config = ConfigDict(str_strip_whitespace=True)

    topic: str = Field(..., min_length=5, max_length=400, description="Editorial topic or thesis.")
    content_format: ContentFormat = Field(default="article", description="Requested editorial format.")
    target_audience: str = Field(
        ..., min_length=3, max_length=240, description="Primary reader profile."
    )
    tone: ContentTone = Field(default="journalistic", description="Voice and tonal register.")
    additional_instructions: str = Field(
        default="",
        max_length=1200,
        description="Optional constraints, angle, or forbidden claims.",
    )
    max_revisions: int | None = Field(
        default=None,
        ge=0,
        le=5,
        description="Optional per-run override for maximum Writer-Reviewer revision cycles.",
    )

    @field_validator("topic", "target_audience")
    @classmethod
    def must_contain_meaningful_text(cls, value: str) -> str:
        if not any(ch.isalnum() for ch in value):
            raise ValueError("Field must contain alphanumeric content.")
        return value


class UpdateDraftRequest(BaseModel):
    """Manual edit saved in the Editor view."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = Field(default=None, max_length=240)
    subtitle: str | None = Field(default=None, max_length=400)
    content_markdown: str = Field(..., min_length=1, max_length=100000)


class RegenerateRequest(BaseModel):
    """Request to regenerate content from an existing run's plan and research."""

    model_config = ConfigDict(str_strip_whitespace=True)

    instructions: str = Field(
        default="",
        max_length=1200,
        description="Editorial guidance for the regenerated draft.",
    )
    tone: ContentTone | None = None
    content_format: ContentFormat | None = None
    max_revisions: int | None = Field(default=None, ge=0, le=3)


# ==============================================================================
# Agent 01 — Planner Schemas
# ==============================================================================


class OutlineSection(BaseModel):
    heading: str = Field(..., description="Section heading.")
    purpose: str = Field(..., description="What this section must accomplish for the reader.")
    key_points: list[str] = Field(default_factory=list, description="Specific beats to cover.")
    target_words: int = Field(default=200, ge=30, le=3000)


class ResearchQuestion(BaseModel):
    question: str = Field(..., description="Concrete factual question requiring verification.")
    search_query: str = Field(..., description="Focused web search query string.")
    priority: Literal["high", "medium", "low"] = Field(default="high")
    rationale: str = Field(default="", description="Why this fact matters to the piece.")


class PlannerLLMOutput(BaseModel):
    """Structured payload generated directly by the Planner model call."""

    objective: str = Field(..., description="Core editorial objective of the piece.")
    audience_profile: str = Field(..., description="Summary of reader expectations and knowledge level.")
    editorial_angle: str = Field(..., description="Distinctive thesis or framing angle.")
    key_takeaways: list[str] = Field(..., min_length=1, max_length=10)
    outline: list[OutlineSection] = Field(..., min_length=2, max_length=10)
    research_questions: list[ResearchQuestion] = Field(..., min_length=2, max_length=8)
    constraints: list[str] = Field(default_factory=list)
    recommended_word_count: int = Field(default=1000, ge=150, le=6000)


class PlannerOutput(PlannerLLMOutput):
    """Validated Planner output persisted in state."""

    queries_capped: bool = False


# ==============================================================================
# Agent 02 — Researcher Schemas
# ==============================================================================


class ResearchSource(BaseModel):
    """Normalized, sanitized web source returned by the search provider."""

    url: str
    title: str
    domain: str
    snippet: str
    query: str
    published_date: str | None = None
    score: float | None = None
    injection_flagged: bool = False
    injection_reasons: list[str] = Field(default_factory=list)


class ResearchFindingLLM(BaseModel):
    claim: str = Field(..., description="Concise factual finding grounded in retrieved excerpts.")
    supporting_urls: list[str] = Field(
        default_factory=list,
        description="EXACT URLs from the provided retrieved sources supporting this claim.",
    )
    evidence_status: EvidenceStatus = Field(
        ...,
        description="verified (multiple or authoritative direct excerpt), partially_verified, uncertain, or conflicting.",
    )
    excerpt_note: str = Field(
        default="", description="Specific caveat, date, or excerpt context."
    )
    question_addressed: str = Field(default="")


class ResearcherLLMOutput(BaseModel):
    """Structured synthesis returned by the Researcher model call."""

    research_summary: str
    findings: list[ResearchFindingLLM] = Field(default_factory=list)
    gaps_and_uncertainties: list[str] = Field(default_factory=list)


class ResearchFinding(BaseModel):
    """Post-validated research finding whose URLs are verified against Tavily results."""

    id: str
    claim: str
    supporting_sources: list[str] = Field(default_factory=list)
    evidence_status: EvidenceStatus
    excerpt_note: str = ""
    question_addressed: str = ""


class ResearchOutput(BaseModel):
    """Complete Researcher stage artifact passed to Writer and Reviewer."""

    research_status: ResearchStatus
    research_summary: str
    sources: list[ResearchSource] = Field(default_factory=list)
    findings: list[ResearchFinding] = Field(default_factory=list)
    gaps_and_uncertainties: list[str] = Field(default_factory=list)
    queries_executed: list[str] = Field(default_factory=list)
    dropped_unverified_urls: list[str] = Field(default_factory=list)
    injection_flags_count: int = 0
    errors: list[str] = Field(default_factory=list)


# ==============================================================================
# Agent 03 — Writer Schemas
# ==============================================================================


class WriterLLMOutput(BaseModel):
    """Structured draft returned by the Writer model call."""

    title: str = Field(..., min_length=3, max_length=240)
    subtitle: str = Field(default="", max_length=400)
    content_markdown: str = Field(..., min_length=50)
    sections_covered: list[str] = Field(default_factory=list)
    cited_source_urls: list[str] = Field(default_factory=list)
    revision_notes: str = Field(
        default="",
        description="Summary of changes made if revising, or approach notes on draft 1.",
    )


class DraftVersion(BaseModel):
    """Persisted draft artifact with server-computed metrics and citation audit."""

    version: int
    title: str
    subtitle: str
    content_markdown: str
    sections_covered: list[str] = Field(default_factory=list)
    cited_source_urls: list[str] = Field(default_factory=list)
    unrecognized_urls: list[str] = Field(default_factory=list)
    revision_notes: str = ""
    word_count: int
    character_count: int
    truncated: bool = False
    is_user_edit: bool = False
    is_regeneration: bool = False
    created_at: str = Field(default_factory=utc_now_iso)


# ==============================================================================
# Agent 04 — Reviewer Schemas
# ==============================================================================


RUBRIC_WEIGHTS: dict[str, float] = {
    "factual_grounding": 0.30,
    "source_integrity": 0.20,
    "structure_and_flow": 0.15,
    "clarity_and_style": 0.15,
    "audience_relevance": 0.10,
    "format_compliance": 0.10,
}


class CriterionScoreLLM(BaseModel):
    criterion: Literal[
        "factual_grounding",
        "source_integrity",
        "structure_and_flow",
        "clarity_and_style",
        "audience_relevance",
        "format_compliance",
    ]
    score: float = Field(..., ge=0.0, le=10.0)
    rationale: str = Field(..., min_length=5)


class ClaimCheck(BaseModel):
    claim: str
    verdict: ClaimVerdict
    severity: ClaimSeverity = "medium"
    evidence_reference: str = ""
    explanation: str = ""


class ReviewerLLMOutput(BaseModel):
    """Structured evaluation returned directly by the Reviewer model call."""

    decision: ReviewDecision
    criteria_scores: list[CriterionScoreLLM] = Field(..., min_length=6, max_length=6)
    unsupported_claims: list[ClaimCheck] = Field(default_factory=list)
    grammar_and_clarity_issues: list[str] = Field(default_factory=list)
    corrections: list[str] = Field(default_factory=list)
    summary: str = Field(..., min_length=10)
    approval_rationale: str = Field(default="")


class CriterionScore(CriterionScoreLLM):
    weight: float


class ReviewReport(BaseModel):
    """Reviewer evaluation after deterministic score aggregation and policy guardrails."""

    draft_version: int
    decision: ReviewDecision
    llm_raw_decision: ReviewDecision
    overall_score: float = Field(..., ge=0.0, le=10.0)
    approval_threshold: float
    criteria_scores: list[CriterionScore]
    unsupported_claims: list[ClaimCheck] = Field(default_factory=list)
    grammar_and_clarity_issues: list[str] = Field(default_factory=list)
    corrections: list[str] = Field(default_factory=list)
    summary: str
    approval_rationale: str = ""
    guardrail_overrides: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now_iso)


# ==============================================================================
# Execution Records & Events
# ==============================================================================


class AgentExecutionRecord(BaseModel):
    """Immutable log record for one invocation of an agent node."""

    id: str
    run_id: str
    agent_name: AgentName
    attempt: int = 1
    cycle: int = 1
    status: ExecutionStatus
    started_at: str
    completed_at: str | None = None
    duration_ms: int | None = None
    model_used: str | None = None
    input_summary: str = ""
    output_data: dict[str, Any] | None = None
    error_message: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class WorkflowEvent(BaseModel):
    """Event emitted to SSE subscribers and persisted for history playback."""

    id: int | None = None
    run_id: str
    event_type: str
    agent_name: AgentName | None = None
    status: str | None = None
    message: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now_iso)


class RunSummary(BaseModel):
    """Lightweight representation for Recent Projects and History lists."""

    id: str
    topic: str
    content_format: ContentFormat
    target_audience: str
    tone: ContentTone
    status: RunStatus
    revision_count: int = 0
    max_revisions: int = 2
    final_title: str | None = None
    latest_score: float | None = None
    research_status: ResearchStatus | None = None
    source_count: int = 0
    word_count: int | None = None
    error_message: str | None = None
    created_at: str
    updated_at: str
    completed_at: str | None = None


class RunDetail(BaseModel):
    """Complete persisted snapshot of a single editorial workflow run."""

    id: str
    topic: str
    content_format: ContentFormat
    target_audience: str
    tone: ContentTone
    additional_instructions: str = ""
    status: RunStatus
    revision_count: int = 0
    max_revisions: int = 2
    plan: PlannerOutput | None = None
    research: ResearchOutput | None = None
    drafts: list[DraftVersion] = Field(default_factory=list)
    reviews: list[ReviewReport] = Field(default_factory=list)
    final_draft: DraftVersion | None = None
    latest_review: ReviewReport | None = None
    executions: list[AgentExecutionRecord] = Field(default_factory=list)
    events: list[WorkflowEvent] = Field(default_factory=list)
    error_message: str | None = None
    created_at: str
    updated_at: str
    completed_at: str | None = None


class ConfigStatusResponse(BaseModel):
    gemini_configured: bool
    tavily_configured: bool
    gemini_model: str
    ready: bool
    missing_credentials: list[str]
    max_revisions: int
    max_search_queries: int
    approval_score_threshold: float
    max_content_length: int
    message: str


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str = "contentflow-ai"
    database_ok: bool
    config: ConfigStatusResponse
    timestamp: str = Field(default_factory=utc_now_iso)
