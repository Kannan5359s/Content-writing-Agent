"""LLM client abstraction and Google Gemini implementation using google-genai."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.services.errors import (
    ConfigurationError,
    EmptyModelResponseError,
    ProviderAuthError,
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    SchemaValidationError,
)
from app.services.sanitizer import redact_secrets


logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class LLMResponseMeta(BaseModel):
    model_used: str
    attempts: int = 1
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class LLMClient(Protocol):
    """Protocol implemented by GeminiLLMClient (and test fakes in automated tests only)."""

    model_name: str

    async def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: type[T],
        temperature: float = 0.2,
    ) -> tuple[T, LLMResponseMeta]:
        """Generate a response validated against response_schema."""
        ...


def _extract_json_object(text: str) -> str:
    """Strip accidental markdown fences around JSON payloads before validation."""
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
    return stripped


def _classify_gemini_error(exc: Exception) -> ProviderError:
    msg = redact_secrets(str(exc))
    lower = msg.lower()
    if any(tok in lower for tok in ("api_key_invalid", "api key not valid", "401", "403", "unauthorized", "permission denied")):
        return ProviderAuthError(
            "Gemini authentication failed. Verify GEMINI_API_KEY in backend/.env.",
            provider="gemini",
            retryable=False,
        )
    if any(tok in lower for tok in ("429", "rate limit", "resource_exhausted", "quota")):
        return ProviderRateLimitError(
            f"Gemini API rate limit or quota exceeded: {msg[:240]}",
            provider="gemini",
            retryable=True,
        )
    if any(tok in lower for tok in ("503", "500", "504", "unavailable", "deadline", "connection", "temporarily")):
        return ProviderError(
            f"Gemini transient service error: {msg[:240]}",
            provider="gemini",
            retryable=True,
        )
    return ProviderError(
        f"Gemini API request failed: {msg[:300]}",
        provider="gemini",
        retryable=False,
    )


class GeminiLLMClient:
    """Production Gemini client using the official google-genai SDK."""

    def __init__(
        self,
        *,
        api_key: str,
        model_name: str = "gemini-flash-latest",
        timeout_seconds: float = 60.0,
        max_retries: int = 2,
    ) -> None:
        if not api_key or not api_key.strip():
            raise ConfigurationError(
                "GEMINI_API_KEY is missing. Configure it in backend/.env.",
                missing_keys=["GEMINI_API_KEY"],
            )
        from google import genai  # Lazy import so tests without network/SDK init stay fast

        self._client = genai.Client(api_key=api_key.strip())
        self.model_name = model_name
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    def _call_sync(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: type[T],
        temperature: float,
    ) -> Any:
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=response_schema,
        )
        return self._client.models.generate_content(
            model=self.model_name,
            contents=prompt,
            config=config,
        )

    async def generate_structured(
        self,
        *,
        system_instruction: str,
        prompt: str,
        response_schema: type[T],
        temperature: float = 0.2,
    ) -> tuple[T, LLMResponseMeta]:
        last_error: Exception | None = None
        total_attempts = self.max_retries + 1

        for attempt in range(1, total_attempts + 1):
            try:
                response = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._call_sync,
                        system_instruction=system_instruction,
                        prompt=prompt,
                        response_schema=response_schema,
                        temperature=temperature,
                    ),
                    timeout=self.timeout_seconds,
                )

                raw_text = getattr(response, "text", None)
                if not raw_text or not str(raw_text).strip():
                    raise EmptyModelResponseError(
                        f"Gemini model '{self.model_name}' returned an empty response.",
                        provider="gemini",
                        retryable=True,
                    )

                cleaned_json = redact_secrets(_extract_json_object(str(raw_text)))
                try:
                    parsed = response_schema.model_validate_json(cleaned_json)
                except ValidationError as exc:
                    # Try loading JSON once to give a clearer error message
                    try:
                        json.loads(cleaned_json)
                    except json.JSONDecodeError as je:
                        raise SchemaValidationError(
                            f"Gemini returned invalid JSON for {response_schema.__name__}: {je}",
                            provider="gemini",
                            retryable=True,
                        ) from exc
                    raise SchemaValidationError(
                        f"Gemini response failed schema validation for {response_schema.__name__}: {exc.errors()[:3]}",
                        provider="gemini",
                        retryable=True,
                    ) from exc

                usage = getattr(response, "usage_metadata", None)
                prompt_tokens = getattr(usage, "prompt_token_count", None) if usage else None
                completion_tokens = getattr(usage, "candidates_token_count", None) if usage else None

                return parsed, LLMResponseMeta(
                    model_used=self.model_name,
                    attempts=attempt,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                )

            except TimeoutError as exc:
                last_error = ProviderTimeoutError(
                    f"Gemini call timed out after {self.timeout_seconds:.0f}s.",
                    provider="gemini",
                    retryable=True,
                )
                logger.warning(
                    "gemini_call_timeout",
                    extra={"attempt": attempt, "max_attempts": total_attempts, "model": self.model_name},
                )
                if attempt >= total_attempts:
                    raise last_error from exc

            except ProviderError as exc:
                last_error = exc
                logger.warning(
                    "gemini_provider_error",
                    extra={
                        "attempt": attempt,
                        "max_attempts": total_attempts,
                        "retryable": exc.retryable,
                        "error": str(exc),
                    },
                )
                if not exc.retryable or attempt >= total_attempts:
                    raise

            except Exception as exc:
                classified = _classify_gemini_error(exc)
                last_error = classified
                logger.warning(
                    "gemini_unexpected_error",
                    extra={
                        "attempt": attempt,
                        "max_attempts": total_attempts,
                        "retryable": classified.retryable,
                        "error": str(classified),
                    },
                )
                if not classified.retryable or attempt >= total_attempts:
                    raise classified from exc

            backoff = min(1.5 * (2 ** (attempt - 1)), 6.0)
            await asyncio.sleep(backoff)

        raise ProviderError(
            f"Gemini call exhausted retries: {last_error}",
            provider="gemini",
            retryable=False,
        )
