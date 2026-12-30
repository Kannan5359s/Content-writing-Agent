"""LangGraph StateGraph orchestrating Planner -> Researcher -> Writer <-> Reviewer."""

from __future__ import annotations

from typing import Any, Literal

from langgraph.graph import END, START, StateGraph

from app.agents.base import RunContext
from app.agents.planner import run_planner
from app.agents.researcher import run_researcher
from app.agents.reviewer import run_reviewer
from app.agents.writer import run_writer
from app.schemas.domain import RunStatus
from app.schemas.state import EditorialState


def route_after_review(state: EditorialState) -> Literal["writer", "end"]:
    """Conditional routing decision after Reviewer evaluation.

    Prevents infinite loops by enforcing max_revisions strictly and terminating
    immediately on approval, rejection, or unavailable-research ceiling.
    """
    review = state.get("current_review")
    if review is None:
        return "end"

    if review.decision == "approved":
        return "end"

    if review.decision == "rejected":
        return "end"

    revision_count = int(state.get("revision_count", 0))
    max_revisions = int(state.get("max_revisions", 2))
    if revision_count >= max_revisions:
        return "end"

    # Avoid burning revision loops when research is unavailable and there are no
    # other actionable draft issues (only the unverified-research guardrail triggered).
    research = state.get("research")
    if (
        research is not None
        and research.research_status == "unavailable"
        and review.llm_raw_decision == "approved"
        and not review.unsupported_claims
        and not review.corrections
    ):
        return "end"

    return "writer"


def derive_final_status(state: EditorialState) -> RunStatus:
    """Map terminal Reviewer outcome into persisted RunStatus."""
    review = state.get("current_review")
    if review is None:
        return "failed"
    if review.decision == "approved":
        return "approved"
    if review.decision == "rejected":
        return "rejected"
    return "completed_with_warnings"


def build_editorial_graph(
    ctx: RunContext,
    *,
    start_from: Literal["planner", "writer"] = "planner",
    checkpointer: Any = None,
):
    """Compile the genuine stateful LangGraph workflow.

    Args:
        ctx: Runtime dependencies (LLM client, search client, repository, event bus).
        start_from: "planner" for a full run, or "writer" when regenerating from saved plan & research.
        checkpointer: Optional LangGraph checkpointer (e.g. AsyncSqliteSaver or MemorySaver).
    """
    graph = StateGraph(EditorialState)

    async def planner_node(state: EditorialState) -> dict:
        return await run_planner(state, ctx)

    async def researcher_node(state: EditorialState) -> dict:
        return await run_researcher(state, ctx)

    async def writer_node(state: EditorialState) -> dict:
        return await run_writer(state, ctx)

    async def reviewer_node(state: EditorialState) -> dict:
        return await run_reviewer(state, ctx)

    graph.add_node("planner", planner_node)
    graph.add_node("researcher", researcher_node)
    graph.add_node("writer", writer_node)
    graph.add_node("reviewer", reviewer_node)

    if start_from == "planner":
        graph.add_edge(START, "planner")
        graph.add_edge("planner", "researcher")
        graph.add_edge("researcher", "writer")
    else:
        graph.add_edge(START, "writer")

    graph.add_edge("writer", "reviewer")
    graph.add_conditional_edges(
        "reviewer",
        route_after_review,
        {
            "writer": "writer",
            "end": END,
        },
    )

    return graph.compile(checkpointer=checkpointer)
