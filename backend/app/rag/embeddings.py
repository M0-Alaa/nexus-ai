from __future__ import annotations

import logging
import math
from collections.abc import Sequence

from google.genai import errors, types

from app.core.config import Settings
from app.db.models import VECTOR_DIMENSIONS
from app.rag.errors import (
    EmbeddingProviderError,
    EmbeddingProviderNotConfigured,
    ProviderRateLimited,
)
from app.rag.gemini_client import gemini_client, is_rate_limit_error, log_provider_failure

logger = logging.getLogger(__name__)


class EmbeddingProvider:
    provider: str
    model: str
    dimensions: int

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        raise NotImplementedError

    def embed_query(self, query: str) -> list[float]:
        raise NotImplementedError


def normalize_embedding(vector: Sequence[float]) -> list[float]:
    values = validate_embedding(vector)
    norm = math.sqrt(sum(value * value for value in values))
    if norm <= 0 or not math.isfinite(norm):
        raise EmbeddingProviderError("The embedding provider returned a zero-norm vector.")
    return [value / norm for value in values]


def validate_embedding(vector: Sequence[float]) -> list[float]:
    try:
        values = [float(value) for value in vector]
    except (TypeError, ValueError):
        raise EmbeddingProviderError("The embedding provider returned invalid values.") from None
    if len(values) != VECTOR_DIMENSIONS or not all(math.isfinite(value) for value in values):
        raise EmbeddingProviderError(
            f"The embedding provider must return {VECTOR_DIMENSIONS} finite values."
        )
    return values


class GeminiEmbeddingProvider(EmbeddingProvider):
    provider = "gemini"
    _batch_size = 100

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.model = settings.embedding_model
        self.dimensions = settings.embedding_dimensions

    @staticmethod
    def _task_config(task_type: str, dimensions: int) -> types.EmbedContentConfig:
        return types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=dimensions,
        )

    def _embed(self, texts: Sequence[str], task_type: str) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        try:
            with gemini_client(self._settings) as client:
                for offset in range(0, len(texts), self._batch_size):
                    batch = list(texts[offset : offset + self._batch_size])
                    response = client.models.embed_content(
                        model=self.model,
                        contents=batch,
                        config=self._task_config(task_type, self.dimensions),
                    )
                    embeddings = response.embeddings or []
                    if len(embeddings) != len(batch):
                        raise EmbeddingProviderError(
                            "The Gemini embedding provider returned an incomplete result."
                        )
                    vectors.extend(normalize_embedding(item.values or []) for item in embeddings)
        except ValueError as exc:
            if str(exc) == "GEMINI_API_KEY is not configured":
                raise EmbeddingProviderNotConfigured(str(exc)) from None
            raise EmbeddingProviderError("The Gemini embedding configuration is invalid.") from None
        except (EmbeddingProviderError, EmbeddingProviderNotConfigured):
            raise
        except errors.APIError as exc:
            log_provider_failure("embedding", exc)
            if is_rate_limit_error(exc):
                raise ProviderRateLimited(
                    "Gemini embedding rate limit reached after bounded retries."
                ) from None
            raise EmbeddingProviderError("The Gemini embedding request failed.") from None
        except Exception as exc:
            log_provider_failure("embedding", exc)
            raise EmbeddingProviderError("The Gemini embedding request failed.") from None
        return vectors

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._embed(texts, "RETRIEVAL_DOCUMENT")

    def embed_query(self, query: str) -> list[float]:
        return self._embed([query], "RETRIEVAL_QUERY")[0]
