from __future__ import annotations

import logging
import math
from collections.abc import Sequence

from openai import OpenAI, OpenAIError

from app.core.config import Settings
from app.db.models import VECTOR_DIMENSIONS
from app.rag.errors import EmbeddingProviderError, EmbeddingProviderNotConfigured

logger = logging.getLogger(__name__)


class EmbeddingProvider:
    model: str

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        raise NotImplementedError

    def embed_query(self, query: str) -> list[float]:
        raise NotImplementedError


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


class OpenAIEmbeddingProvider(EmbeddingProvider):
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.model = settings.embedding_model

    def _client(self) -> OpenAI:
        configured_key = self._settings.embedding_api_key or self._settings.openai_api_key
        if configured_key is None or not configured_key.get_secret_value().strip():
            raise EmbeddingProviderNotConfigured(
                "Configure OPENAI_API_KEY or EMBEDDING_API_KEY to process documents."
            )
        base_url = (
            self._settings.embedding_base_url
            if self._settings.embedding_provider == "openai_compatible"
            else None
        )
        try:
            return OpenAI(
                api_key=configured_key.get_secret_value(),
                base_url=base_url,
                timeout=45,
                max_retries=1,
            )
        except (TypeError, ValueError):
            raise EmbeddingProviderError(
                "The embedding provider configuration is invalid."
            ) from None

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        try:
            with self._client() as client:
                for offset in range(0, len(texts), 64):
                    batch = texts[offset : offset + 64]
                    response = client.embeddings.create(model=self.model, input=list(batch))
                    ordered = sorted(response.data, key=lambda item: item.index)
                    vectors.extend(validate_embedding(item.embedding) for item in ordered)
        except EmbeddingProviderError:
            raise
        except OpenAIError as exc:
            logger.warning("Embedding provider request failed (%s)", type(exc).__name__)
            raise EmbeddingProviderError("The embedding provider request failed.") from None
        if len(vectors) != len(texts):
            raise EmbeddingProviderError("The embedding provider returned an incomplete result.")
        return vectors

    def embed_query(self, query: str) -> list[float]:
        return self.embed_documents([query])[0]
