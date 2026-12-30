"""Typed error hierarchy for provider integrations and agent execution."""

from __future__ import annotations


class ContentFlowError(Exception):
    """Base application exception."""


class ConfigurationError(ContentFlowError):
    """Raised when required environment variables or credentials are missing."""

    def __init__(self, message: str, missing_keys: list[str] | None = None):
        super().__init__(message)
        self.missing_keys = missing_keys or []


class ProviderError(ContentFlowError):
    """Base error for external LLM or search provider calls."""

    def __init__(self, message: str, *, provider: str, retryable: bool = False):
        super().__init__(message)
        self.provider = provider
        self.retryable = retryable


class ProviderAuthError(ProviderError):
    """Raised on invalid or unauthorized API credentials."""


class ProviderRateLimitError(ProviderError):
    """Raised when an upstream API rate-limits requests (HTTP 429)."""


class ProviderTimeoutError(ProviderError):
    """Raised when an upstream request exceeds its timeout budget."""


class EmptyModelResponseError(ProviderError):
    """Raised when an LLM returns an empty or null payload."""


class SchemaValidationError(ProviderError):
    """Raised when an LLM response cannot be validated against the target Pydantic schema."""
