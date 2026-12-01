"""
Shared Gemini Developer API client helpers.

Used by resume extraction and AI job evaluation so we do not maintain
two separate HTTP/client stacks.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from app.utils.config import settings

logger = logging.getLogger(__name__)

_SENSITIVE_PATTERNS = (
    re.compile(r"(?i)(api[_-]?key|authorization|bearer)\s*[:=]\s*\S+"),
    re.compile(r"\bAIza[0-9A-Za-z\-_]{10,}\b"),
    re.compile(
        r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"
    ),
    re.compile(r"(?:\+?\d[\d\-\s().]{7,}\d)"),
)


class GeminiClientError(Exception):
    """Mapped Gemini / transport failure."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "gemini_error",
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.retryable = retryable


def sanitize_error_text(text: str, *, api_key: str | None = None) -> str:
    cleaned = str(text or "")
    if api_key:
        cleaned = cleaned.replace(api_key, "[REDACTED_API_KEY]")
    for pattern in _SENSITIVE_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned[:800]


def require_api_key() -> str:
    key = (settings.GEMINI_API_KEY or "").strip()
    if not key:
        raise GeminiClientError(
            "Gemini API key is not configured. Set GEMINI_API_KEY in the backend environment.",
            code="missing_api_key",
            retryable=False,
        )
    return key


def scrub_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Remove additionalProperties for Gemini Developer API structured output."""

    def _scrub(node: Any) -> None:
        if isinstance(node, dict):
            node.pop("additionalProperties", None)
            for value in list(node.values()):
                _scrub(value)
        elif isinstance(node, list):
            for value in node:
                _scrub(value)

    _scrub(schema)
    return schema


def build_httpx_client():
    """httpx client with connect timeout and optional IPv4 binding."""
    import httpx

    timeout = httpx.Timeout(
        connect=max(1.0, settings.GEMINI_CONNECT_TIMEOUT_MS / 1000.0),
        read=max(1.0, settings.GEMINI_TIMEOUT_MS / 1000.0),
        write=30.0,
        pool=10.0,
    )
    kwargs: dict[str, Any] = {"timeout": timeout}
    if settings.GEMINI_FORCE_IPV4:
        kwargs["transport"] = httpx.HTTPTransport(local_address="0.0.0.0")
        logger.info(
            "Gemini httpx client forcing IPv4 "
            "(connect_timeout_ms=%s read_timeout_ms=%s)",
            settings.GEMINI_CONNECT_TIMEOUT_MS,
            settings.GEMINI_TIMEOUT_MS,
        )
    else:
        logger.info(
            "Gemini httpx client using default address family "
            "(connect_timeout_ms=%s read_timeout_ms=%s)",
            settings.GEMINI_CONNECT_TIMEOUT_MS,
            settings.GEMINI_TIMEOUT_MS,
        )
    return httpx.Client(**kwargs)


def build_genai_client(api_key: str, *, httpx_client):
    from google import genai
    from google.genai import types

    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=settings.GEMINI_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=1),
            httpx_client=httpx_client,
        ),
    )


def exception_http_status(exc: BaseException) -> int | None:
    for attr in ("code", "status_code", "status"):
        value = getattr(exc, attr, None)
        if isinstance(value, int):
            return value
    return None


def map_api_error(exc: Exception) -> GeminiClientError:
    code = exception_http_status(exc)
    message = getattr(exc, "message", None) or str(exc)

    is_api_error = False
    try:
        from google.genai import errors as genai_errors

        is_api_error = isinstance(exc, genai_errors.APIError)
    except ImportError:  # pragma: no cover
        is_api_error = False

    try:
        from google.genai import _interactions as inter_errors

        is_api_error = is_api_error or isinstance(
            exc,
            (
                inter_errors.APIStatusError,
                inter_errors.APITimeoutError,
                inter_errors.APIConnectionError,
            ),
        )
    except ImportError:  # pragma: no cover
        pass

    if is_api_error or isinstance(code, int):
        http_code = int(code or 0)
        if http_code in (401, 403):
            return GeminiClientError(
                "Gemini API key is invalid or unauthorized.",
                code="invalid_api_key",
                retryable=False,
            )
        if http_code == 429:
            return GeminiClientError(
                "Gemini rate limit or quota exceeded. Try again later.",
                code="rate_limit",
                retryable=True,
            )
        if http_code in (408, 504) or "timeout" in str(message).lower() or "deadline" in str(message).lower():
            return GeminiClientError(
                "Gemini request timed out.",
                code="timeout",
                retryable=True,
            )
        if http_code in (503,) or "high demand" in str(message).lower() or "unavailable" in str(message).lower():
            return GeminiClientError(
                "Gemini service temporarily unavailable. Try again later.",
                code="service_unavailable",
                retryable=True,
            )
        if http_code >= 500:
            return GeminiClientError(
                "Gemini service error. Try again later.",
                code="service_error",
                retryable=True,
            )
        if http_code == 404:
            return GeminiClientError(
                f"Gemini model or endpoint not found (404): {sanitize_error_text(str(message))}",
                code="not_found",
                retryable=False,
            )
        return GeminiClientError(
            f"Gemini request failed ({http_code}): {sanitize_error_text(str(message))}",
            code="gemini_error",
            retryable=False,
        )

    try:
        import httpx

        if isinstance(
            exc,
            (
                httpx.ConnectTimeout,
                httpx.ReadTimeout,
                httpx.WriteTimeout,
                httpx.PoolTimeout,
                httpx.TimeoutException,
            ),
        ):
            return GeminiClientError(
                "Gemini request timed out while connecting or reading.",
                code="timeout",
                retryable=True,
            )
        if isinstance(exc, (httpx.ConnectError, httpx.NetworkError)):
            return GeminiClientError(
                "Could not connect to Gemini API. Check network / IPv6.",
                code="connection_error",
                retryable=True,
            )
    except ImportError:  # pragma: no cover
        pass

    text = str(exc).lower()
    if "timeout" in text or "timed out" in text or "deadline" in text:
        return GeminiClientError(
            "Gemini request timed out.",
            code="timeout",
            retryable=True,
        )
    if "connect" in text or "network" in text or "name or service not known" in text:
        return GeminiClientError(
            "Could not connect to Gemini API. Check network / IPv6.",
            code="connection_error",
            retryable=True,
        )
    if "additionalproperties" in text:
        return GeminiClientError(
            "Gemini rejected the response schema (additionalProperties is not "
            "supported on the Gemini Developer API).",
            code="schema_unsupported",
            retryable=False,
        )
    return GeminiClientError(
        f"Gemini request failed: {sanitize_error_text(str(exc))}",
        code="gemini_error",
        retryable=False,
    )
