"""LangGraph shared TypedDict workflow state."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict

from app.schemas.domain import (
    AgentExecutionRecord,
    ContentFormat,
    ContentTone,
    DraftVersion,
    PlannerOutput,
    ResearchOutput,
    ReviewReport,
    RunStatus,
)


class EditorialState(TypedDict, total=False):
    """Shared stateful contract passed across Planner, Researcher, Writer, and Reviewer."""

    # Input brief
    run_id: str
    topic: str
    content_format: ContentFormat
    target_audience: str
    tone: ContentTone
    additional_instructions: str
    max_revisions: int
    approval_score_threshold: float
    max_content_length: int
    max_search_queries: int
    max_results_per_query: int

    # Optional regeneration guidance (when re-entering Writer directly)
    regeneration_instructions: str
    is_regeneration: bool

    # Agent outputs
    plan: PlannerOutput | None
    research: ResearchOutput | None
    current_draft: DraftVersion | None
    current_review: ReviewReport | None

    # Accumulated history (LangGraph reducer appends automatically)
    drafts: Annotated[list[DraftVersion], operator.add]
    reviews: Annotated[list[ReviewReport], operator.add]
    executions: Annotated[list[AgentExecutionRecord], operator.add]

    # Control flow
    revision_count: int
    draft_sequence: int
    final_status: RunStatus
    error_message: str | None
    failed_stage: str | None
    metadata: dict[str, Any]
