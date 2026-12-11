from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import closing, contextmanager

from google import genai
from google.genai import types

from app.core.config import Settings

logger = logging.getLogger(__name__)


def create_gemini_client(settings: Settings) -> genai.Client:
    """Create a backend-only Gemini client with explicit bounded retries."""
    if settings.gemini_api_key is None or not settings.gemini_api_key.get_secret_value().strip():
        raise ValueError("GEMINI_API_KEY is not configured")

    retry_options = types.HttpRetryOptions(
        attempts=settings.provider_retry_attempts,
        initial_delay=settings.provider_retry_initial_delay_seconds,
        max_delay=settings.provider_retry_max_delay_seconds,
        exp_base=2.0,
        jitter=settings.provider_retry_jitter,
        http_status_codes=[408, 429, 500, 502, 503, 504, 529],
    )
    return genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(retry_options=retry_options),
    )


@contextmanager
def gemini_client(settings: Settings) -> Iterator[genai.Client]:
    client = create_gemini_client(settings)
    with closing(client):
        yield client


def log_provider_failure(operation: str, exc: Exception) -> None:
    """Log only safe error metadata; provider payloads and credentials stay private."""
    status_code = getattr(exc, "code", None)
    logger.warning(
        "Gemini %s request failed (error=%s, status=%s)",
        operation,
        type(exc).__name__,
        status_code if isinstance(status_code, int) else "unknown",
    )


def is_rate_limit_error(exc: Exception) -> bool:
    return getattr(exc, "code", None) == 429
