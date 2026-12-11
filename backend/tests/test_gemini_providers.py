from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from google.genai import errors
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.rag.embeddings import GeminiEmbeddingProvider
from app.rag.errors import (
    EmbeddingProviderError,
    EmbeddingProviderNotConfigured,
    ProviderRateLimited,
)
from app.rag.generation import GeminiAnswerProvider


def settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "database_url": SecretStr("sqlite://"),
        "jwt_secret_key": SecretStr("test-signing-key"),
        "gemini_api_key": SecretStr("unit-test-gemini-key"),
    }
    values.update(overrides)
    return Settings(**values)


def test_document_embedding_uses_retrieval_document_and_normalizes_vectors():
    client = MagicMock()
    client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[1.0] * 1536)]
    )
    provider = GeminiEmbeddingProvider(settings())

    with patch("app.rag.gemini_client.genai.Client", return_value=client) as make_client:
        vectors = provider.embed_documents(["Northstar return policy"])

    assert len(vectors) == 1
    assert len(vectors[0]) == 1536
    assert sum(value * value for value in vectors[0]) == pytest.approx(1.0)
    config = client.models.embed_content.call_args.kwargs["config"]
    assert config.task_type == "RETRIEVAL_DOCUMENT"
    assert config.output_dimensionality == 1536
    retry_options = make_client.call_args.kwargs["http_options"].retry_options
    assert retry_options.attempts == 3
    assert retry_options.exp_base == 2.0
    assert retry_options.jitter == 0.5


def test_query_embedding_uses_retrieval_query_task_type():
    client = MagicMock()
    client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[1.0] + [0.0] * 1535)]
    )
    provider = GeminiEmbeddingProvider(settings())

    with patch("app.rag.gemini_client.genai.Client", return_value=client):
        vector = provider.embed_query("How long is the return window?")

    assert len(vector) == 1536
    assert client.models.embed_content.call_args.kwargs["config"].task_type == "RETRIEVAL_QUERY"


def test_embedding_provider_rejects_wrong_dimensions():
    client = MagicMock()
    client.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[1.0] * 768)]
    )

    with patch("app.rag.gemini_client.genai.Client", return_value=client):
        with pytest.raises(EmbeddingProviderError, match="1536"):
            GeminiEmbeddingProvider(settings()).embed_documents(["Too few dimensions"])


def test_embedding_provider_reports_rate_limit_after_sdk_retries():
    client = MagicMock()
    client.models.embed_content.side_effect = errors.ClientError(
        code=429,
        response_json={"error": {"message": "rate limit"}},
    )

    with patch("app.rag.gemini_client.genai.Client", return_value=client):
        with pytest.raises(ProviderRateLimited):
            GeminiEmbeddingProvider(settings()).embed_documents(["Retry boundedly"])


def test_missing_gemini_key_fails_without_a_provider_request():
    client_factory = MagicMock()
    with patch("app.rag.gemini_client.genai.Client", client_factory):
        with pytest.raises(EmbeddingProviderNotConfigured):
            GeminiEmbeddingProvider(settings(gemini_api_key=None)).embed_documents(["No key"])
    client_factory.assert_not_called()


def test_configuration_rejects_models_outside_the_approved_free_tier_profile():
    with pytest.raises(ValidationError, match="verified free-tier"):
        settings(llm_model="gemini-4-carbon")
    with pytest.raises(ValidationError, match="gemini-embedding-001"):
        settings(embedding_model="text-embedding-3-small")


def test_answer_provider_preserves_allowed_citations_and_removes_unknown_labels():
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(
        text="Eligible items may be returned within 30 days [S1]. [S7]"
    )

    with patch("app.rag.gemini_client.genai.Client", return_value=client):
        answer = GeminiAnswerProvider(settings()).generate(
            "What is the return period?",
            [
                {
                    "label": "S1",
                    "filename": "returns.md",
                    "location": "",
                    "content": "Items may be returned within 30 days.",
                }
            ],
        )

    assert "[S1]" in answer
    assert "[S7]" not in answer
    assert client.models.generate_content.call_args.kwargs["model"] == "gemini-3.8-flash"
    assert client.models.generate_content.call_args.kwargs["config"].max_output_tokens == 600
