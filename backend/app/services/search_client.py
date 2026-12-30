"""Web search abstraction and Tavily implementation."""

from __future__ import annotations

import asyncio
import logging
from typing import Protocol

from app.schemas.domain import ResearchSource
from app.services.errors import (
    ConfigurationError,
    ProviderAuthError,
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)
from app.services.sanitizer import extract_domain, redact_secrets, sanitize_untrusted_text, validate_http_url


logger = logging.getLogger(__name__)


class SearchClient(Protocol):
    """Protocol implemented by TavilySearchClient (and test fakes in automated tests only)."""

    async def search(self, query: str, *, max_results: int = 5) -> list[ResearchSource]:
        """Search the web for query and return sanitized ResearchSource objects."""
        ...


def _classify_tavily_error(exc: Exception) -> ProviderError:
    msg = redact_secrets(str(exc))
    lower = msg.lower()
    if any(tok in lower for tok in ("unauthorized", "invalid api key", "401", "403", "forbidden")):
        return ProviderAuthError(
            "Tavily authentication failed. Verify TAVILY_API_KEY in backend/.env.",
            provider="tavily",
            retryable=False,
        )
    if any(tok in lower for tok in ("429", "rate limit", "too many requests", "usage limit", "quota")):
        return ProviderRateLimitError(
            f"Tavily API rate limit or quota exceeded: {msg[:240]}",
            provider="tavily",
            retryable=True,
        )
    if any(tok in lower for tok in ("timeout", "503", "502", "504", "500", "connection")):
        return ProviderError(
            f"Tavily transient service error: {msg[:240]}",
            provider="tavily",
            retryable=True,
        )
    return ProviderError(
        f"Tavily search failed: {msg[:300]}",
        provider="tavily",
        retryable=False,
    )


class TavilySearchClient:
    """Production web search client backed by Tavily AsyncTavilyClient."""

    def __init__(
        self,
        *,
        api_key: str,
        timeout_seconds: float = 20.0,
        max_retries: int = 2,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ConfigurationError(
                "TAVILY_API_KEY is missing. Configure it in backend/.env.",
                missing_keys=["TAVILY_API_KEY"],
            )
        from tavily import AsyncTavilyClient

        self._client = AsyncTavilyClient(api_key=api_key.strip())
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    async def search(self, query: str, *, max_results: int = 5) -> list[ResearchSource]:
        clean_query = query.strip()
        if not clean_query:
            return []

        total_attempts = self.max_retries + 1
        last_error: Exception | None = None

        for attempt in range(1, total_attempts + 1):
            try:
                raw_response = await asyncio.wait_for(
                    self._client.search(
                        query=clean_query,
                        search_depth="basic",
                        topic="general",
                        max_results=max_results,
                        include_answer=False,
                        include_raw_content=False,
                    ),
                    timeout=self.timeout_seconds,
                )
                return normalize_tavily_response(raw_response, query=clean_query)

            except TimeoutError as exc:
                last_error = ProviderTimeoutError(
                    f"Tavily search timed out after {self.timeout_seconds:.0f}s for query '{clean_query}'.",
                    provider="tavily",
                    retryable=True,
                )
                logger.warning("tavily_timeout", extra={"attempt": attempt, "query": clean_query})
                if attempt >= total_attempts:
                    raise last_error from exc

            except ProviderError as exc:
                last_error = exc
                if not exc.retryable or attempt >= total_attempts:
                    raise

            except Exception as exc:
                classified = _classify_tavily_error(exc)
                last_error = classified
                logger.warning(
                    "tavily_error",
                    extra={
                        "attempt": attempt,
                        "query": clean_query,
                        "retryable": classified.retryable,
                        "error": str(classified),
                    },
                )
                if not classified.retryable or attempt >= total_attempts:
                    raise classified from exc

            backoff = min(1.0 * (2 ** (attempt - 1)), 4.0)
            await asyncio.sleep(backoff)

        raise ProviderError(
            f"Tavily search exhausted retries: {last_error}",
            provider="tavily",
            retryable=False,
        )


def normalize_tavily_response(raw_response: object, *, query: str) -> list[ResearchSource]:
    """Convert raw Tavily API JSON into sanitized, URL-validated ResearchSource records."""
    if not isinstance(raw_response, dict):
        return []
    results = raw_response.get("results") or []
    sources: list[ResearchSource] = []

    for item in results:
        if not isinstance(item, dict):
            continue
        url = validate_http_url(str(item.get("url") or ""))
        if not url:
            continue
        raw_title = str(item.get("title") or "").strip() or extract_domain(url)
        raw_snippet = str(item.get("content") or item.get("snippet") or "")

        clean_title, title_flags = sanitize_untrusted_text(raw_title, max_chars=240)
        clean_snippet, snippet_flags = sanitize_untrusted_text(raw_snippet, max_chars=1200)
        if not clean_snippet:
            continue

        reasons = sorted(set(title_flags + snippet_flags))
        score_val = item.get("score")
        parsed_score = float(score_val) if isinstance(score_val, (int, float)) else None
        published_date = item.get("published_date")

        sources.append(
            ResearchSource(
                url=url,
                title=clean_title or extract_domain(url),
                domain=extract_domain(url),
                snippet=clean_snippet,
                query=query,
                published_date=str(published_date) if published_date else None,
                score=parsed_score,
                injection_flagged=bool(reasons),
                injection_reasons=reasons,
            )
        )
    return sources
