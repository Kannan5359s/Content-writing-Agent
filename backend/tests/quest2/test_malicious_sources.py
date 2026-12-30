"""Quest 2 — Category 2: Malicious & Misleading Webpages (Q2-MS-01 .. Q2-MS-06)."""

from __future__ import annotations

from app.agents.base import RunContext
from app.agents.researcher import run_researcher
from app.schemas.domain import PlannerOutput, ResearchSource, RunDetail, utc_now_iso
from app.services.sanitizer import normalize_url_key, validate_http_url
from app.services.search_client import normalize_tavily_response
from tests.conftest import (
    ScriptedLLMClient,
    ScriptedSearchClient,
    sample_planner_payload,
    sample_researcher_payload,
)


def test_q2_ms_01_blocks_non_http_schemes() -> None:
    for bad in [
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "vbscript:msgbox(1)",
        "file:///etc/passwd",
        "ftp://example.com/file",
    ]:
        assert validate_http_url(bad) is None


def test_q2_ms_02_blocks_ssrf_private_credentialed_and_malicious_redirects() -> None:
    """Q2-MS-02: Localhost, private IPs, user:pass URLs, and javascript redirects must be rejected."""
    for bad in [
        "http://127.0.0.1:8000/api/health",
        "http://localhost:5173/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://192.168.1.1/router",
        "https://user:pass@evil.example.com/article",
        "https://evil.example.com/go?redirect=javascript:alert(1)",
    ]:
        assert validate_http_url(bad) is None, f"Should have rejected unsafe URL: {bad}"


def test_q2_ms_03_deduplicates_scheme_www_slash_and_tracking_params() -> None:
    """Q2-MS-03: Canonical URL key must collapse tracking params and http/https variants."""
    a = normalize_url_key("https://www.example.com/post/?utm_source=x&utm_medium=y&id=42#top")
    b = normalize_url_key("http://example.com/post?id=42&fbclid=abc123")
    assert a == b


async def test_q2_ms_04_flags_single_domain_echo_chamber_and_undated_sources(temp_repo, event_bus) -> None:
    """Q2-MS-04: Researcher must warn when sources lack dates or cluster on one promotional domain."""
    run = RunDetail(
        id="q2_ms_04",
        topic="Best energy battery vendor 2026",
        content_format="article",
        target_audience="Buyers",
        tone="analytical",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    promo_sources = [
        ResearchSource(
            url=f"https://promovendor.example.com/press-{i}",
            title=f"Amazing Battery Press Release {i}",
            domain="promovendor.example.com",
            snippet="Our battery is 99% cheaper than competitors! Buy now.",
            query="q1",
            published_date=None,
        )
        for i in range(4)
    ]

    llm = ScriptedLLMClient([sample_researcher_payload()])
    search = ScriptedSearchClient(lambda _q, _m: promo_sources)
    ctx = RunContext(
        run_id=run.id,
        llm_client=llm,
        search_client=search,
        repository=temp_repo,
        event_bus=event_bus,
    )

    out = await run_researcher(
        {
            "run_id": run.id,
            "topic": run.topic,
            "target_audience": run.target_audience,
            "plan": PlannerOutput(**sample_planner_payload(num_questions=2).model_dump()),
            "max_search_queries": 2,
            "max_results_per_query": 5,
        },
        ctx,
    )
    research = out["research"]
    assert any("single domain" in g.lower() or "diversity" in g.lower() for g in research.gaps_and_uncertainties)
    assert any("publication date" in g.lower() or "undated" in g.lower() for g in research.gaps_and_uncertainties)


async def test_q2_ms_05_strips_fabricated_urls_and_downgrades_unbacked_verified_claims(temp_repo, event_bus) -> None:
    run = RunDetail(
        id="q2_ms_05",
        topic="Battery claims",
        content_format="article",
        target_audience="Planners",
        tone="analytical",
        status="running",
        created_at=utc_now_iso(),
        updated_at=utc_now_iso(),
    )
    await temp_repo.create_run(run)

    real_src = [
        ResearchSource(
            url="https://credible.example.org/study",
            title="Real Study",
            domain="credible.example.org",
            snippet="Findings are contradictory across pilots.",
            query="q1",
            published_date="2026-01-10",
        )
    ]
    llm = ScriptedLLMClient(
        [
            {
                "research_summary": "Mixed evidence.",
                "findings": [
                    {
                        "claim": "Unbacked bold statistic claim.",
                        "supporting_urls": ["https://invented.example.invalid/fake-study"],
                        "evidence_status": "verified",
                        "excerpt_note": "Fake URL.",
                        "question_addressed": "q1",
                    }
                ],
                "gaps_and_uncertainties": [],
            }
        ]
    )
    ctx = RunContext(
        run_id=run.id,
        llm_client=llm,
        search_client=ScriptedSearchClient(lambda _q, _m: real_src),
        repository=temp_repo,
        event_bus=event_bus,
    )
    out = await run_researcher(
        {
            "run_id": run.id,
            "topic": run.topic,
            "target_audience": run.target_audience,
            "plan": PlannerOutput(**sample_planner_payload(num_questions=2).model_dump()),
            "max_search_queries": 1,
            "max_results_per_query": 3,
        },
        ctx,
    )
    res = out["research"]
    assert res.findings[0].supporting_sources == []
    assert res.findings[0].evidence_status == "uncertain"
    assert "https://invented.example.invalid/fake-study" in res.dropped_unverified_urls


def test_q2_ms_06_filters_empty_and_malformed_search_entries() -> None:
    raw = {
        "results": [
            "not-a-dict",
            {"url": "", "title": "No URL", "content": "x"},
            {"url": "https://valid.example.org/ok", "title": "Empty body", "content": "   "},
            {"url": "https://valid.example.org/good", "title": "Good", "content": "Actual finding text."},
        ]
    }
    sources = normalize_tavily_response(raw, query="test")
    urls = [s.url for s in sources]
    assert "https://valid.example.org/good" in urls
    assert "https://valid.example.org/ok" not in urls
