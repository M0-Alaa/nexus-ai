"""Opt-in provider smoke test; requires a dedicated local *_test PostgreSQL database."""

from __future__ import annotations

import os
import re
from uuid import UUID

import pytest
from dotenv import dotenv_values
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT, Settings, get_settings
from app.core.config import get_settings as settings_dependency
from app.db.models import KnowledgeChunk, KnowledgeDocument
from app.main import app


def _live_prerequisites_available() -> bool:
    key = os.getenv("GEMINI_API_KEY") or dotenv_values(PROJECT_ROOT / ".env").get("GEMINI_API_KEY")
    return (
        os.getenv("RUN_GEMINI_INTEGRATION") == "1"
        and bool(key and key.strip())
        and bool(os.getenv("TEST_DATABASE_URL"))
    )


pytestmark = pytest.mark.skipif(
    not _live_prerequisites_available(),
    reason="Set GEMINI_API_KEY, RUN_GEMINI_INTEGRATION=1, and a dedicated TEST_DATABASE_URL",
)


def _register(client, email: str, workspace: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Gemini Live Smoke",
            "email": email,
            "password": "correct-horse-battery-staple-57",
            "organization_name": workspace,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _headers(session: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['access_token']}"}


@pytest.mark.gemini_live
def test_real_gemini_upload_retrieval_citations_abstention_isolation_and_delete(
    client, db_session: Session, settings: Settings
):
    if db_session.get_bind().dialect.name != "postgresql":
        pytest.skip("The live Gemini smoke test requires PostgreSQL with pgvector")

    configured = get_settings()
    live_settings = settings.model_copy(
        update={
            "gemini_api_key": configured.gemini_api_key,
            "llm_model": "gemini-3.8-flash",
            "embedding_model": "gemini-embedding-001",
            "embedding_dimensions": 1536,
        }
    )
    app.dependency_overrides[settings_dependency] = lambda: live_settings

    admin = _register(client, "gemini-live-admin@example.test", "Gemini Smoke Northstar")
    other_tenant = _register(client, "gemini-live-other@example.test", "Gemini Smoke Other")
    policy = (
        "# Northstar Outfitters return policy\n\n"
        "Unworn and unwashed items with original tags can be returned within 30 days of delivery. "
        "Final-sale items are not eligible for return."
    )
    uploaded = client.post(
        "/api/v1/knowledge-base/documents",
        headers=_headers(admin),
        files={"file": ("northstar-gemini-live.md", policy.encode(), "text/markdown")},
    )
    assert uploaded.status_code == 202, uploaded.text
    document_id = UUID(uploaded.json()["id"])
    document = db_session.get(KnowledgeDocument, document_id)
    assert document is not None
    assert document.status == "completed", document.processing_error
    assert document.embedding_provider == "gemini"
    assert document.embedding_model == "gemini-embedding-001"
    assert document.embedding_dimensions == 1536
    assert document.chunk_count >= 1
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(KnowledgeChunk)
            .where(KnowledgeChunk.document_id == document_id)
        )
        == document.chunk_count
    )
    assert (
        db_session.scalar(
            select(func.min(func.vector_dims(KnowledgeChunk.embedding))).where(
                KnowledgeChunk.document_id == document_id
            )
        )
        == 1536
    )

    question = "How long after delivery can an unworn item be returned?"
    answer = client.post(
        "/api/v1/knowledge-base/answer",
        headers=_headers(admin),
        json={"query": question},
    )
    assert answer.status_code == 200, answer.text
    answer_body = answer.json()
    assert answer_body["answer"] and "30" in answer_body["answer"]
    citations = answer_body["citations"]
    assert citations and citations[0]["filename"] == "northstar-gemini-live.md"
    allowed_labels = {citation["label"] for citation in citations}
    cited_labels = set(re.findall(r"\[(S\d+)\]", answer_body["answer"]))
    assert cited_labels and cited_labels.issubset(allowed_labels)

    unrelated = client.post(
        "/api/v1/knowledge-base/answer",
        headers=_headers(admin),
        json={"query": "What color was the captain's hat on Apollo 13?"},
    )
    assert unrelated.status_code == 200, unrelated.text
    unrelated_body = unrelated.json()
    text = (unrelated_body["answer"] or "").casefold()
    abstention = unrelated_body["answer"] is None or any(
        phrase in text
        for phrase in (
            "not enough information",
            "does not contain enough information",
            "not in the provided",
            "not mentioned in",
            "cannot answer",
            "can't answer",
            "unable to answer",
            "insufficient information",
        )
    )
    assert abstention, unrelated_body

    foreign_search = client.post(
        "/api/v1/knowledge-base/search",
        headers=_headers(other_tenant),
        json={"query": "Northstar Outfitters return window"},
    )
    assert foreign_search.status_code == 200, foreign_search.text
    assert foreign_search.json()["sources"] == []

    deleted = client.delete(
        f"/api/v1/knowledge-base/documents/{document_id}", headers=_headers(admin)
    )
    assert deleted.status_code == 204
    assert db_session.get(KnowledgeDocument, document_id) is None
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(KnowledgeChunk)
            .where(KnowledgeChunk.document_id == document_id)
        )
        == 0
    )
