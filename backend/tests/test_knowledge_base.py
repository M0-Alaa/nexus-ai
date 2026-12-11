from __future__ import annotations

from uuid import UUID

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import KnowledgeChunk, KnowledgeDocument
from app.main import app
from app.rag.dependencies import get_answer_provider, get_embedding_provider
from app.rag.errors import EmbeddingProviderNotConfigured


def register(client, email: str, workspace: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Knowledge User",
            "email": email,
            "password": "correct-horse-battery-staple-42",
            "organization_name": workspace,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def bearer(session: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {session['access_token']}"}


def vector_for(text: str) -> list[float]:
    """Synthetic vectors used only to validate ordering in isolated tests."""
    lower = text.casefold()
    vector = [0.0] * 1536
    if any(term in lower for term in ("return", "returns", "refund", "exchange", "receipt")):
        vector[0] = 1.0
    elif any(term in lower for term in ("shipping", "delivery", "tracking", "carrier")):
        vector[1] = 1.0
    else:
        vector[2] = 1.0
    return vector


class TestEmbeddingProvider:
    provider = "test"
    model = "isolated-test-embedding"
    dimensions = 1536

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vector_for(text) for text in texts]

    def embed_query(self, query: str) -> list[float]:
        return vector_for(query)


class MissingEmbeddingProvider(TestEmbeddingProvider):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        del texts
        raise EmbeddingProviderNotConfigured("Configure EMBEDDING_API_KEY for this test.")


class TestAnswerProvider:
    def generate(self, question: str, sources: list[dict[str, str]]) -> str:
        del question
        assert sources
        return f"{sources[0]['content']} [{sources[0]['label']}]"


def use_test_providers(embedding=None):
    app.dependency_overrides[get_embedding_provider] = lambda: embedding or TestEmbeddingProvider()
    app.dependency_overrides[get_answer_provider] = lambda: TestAnswerProvider()


def upload(
    client,
    session: dict,
    filename: str,
    content: bytes,
    content_type: str = "text/plain",
    **data,
):
    return client.post(
        "/api/v1/knowledge-base/documents",
        headers=bearer(session),
        files={"file": (filename, content, content_type)},
        data=data,
    )


def test_upload_extract_chunk_retrieve_cite_and_delete(client, db_session: Session, settings):
    use_test_providers()
    admin = register(client, "knowledge-admin@example.com", "Atlas Retail")
    headers = bearer(admin)
    policy = (
        b"Returns and refunds\n\n"
        b"Customers may return eligible items within 30 days of delivery. "
        b"Keep the original receipt when requesting a refund."
    )
    unrelated = b"Shipping updates\n\nCarriers provide a tracking link after dispatch."

    first_upload = upload(client, admin, "return-policy.md", policy, "text/markdown")
    second_upload = upload(client, admin, "shipping.txt", unrelated)
    assert first_upload.status_code == second_upload.status_code == 202
    first_id = first_upload.json()["id"]

    listed = client.get("/api/v1/knowledge-base/documents", headers=headers)
    assert listed.status_code == 200
    indexed = {document["id"]: document for document in listed.json()}
    assert indexed[first_id]["status"] == "completed"
    assert indexed[first_id]["chunk_count"] >= 1
    assert indexed[first_id]["embedding_provider"] == "test"
    assert indexed[first_id]["embedding_model"] == "isolated-test-embedding"
    assert indexed[first_id]["embedding_dimensions"] == 1536

    search = client.post(
        "/api/v1/knowledge-base/search",
        headers=headers,
        json={"query": "How long can a customer return an item?"},
    )
    assert search.status_code == 200
    assert search.json()["sources"][0]["filename"] == "return-policy.md"
    assert search.json()["sources"][0]["label"] == "S1"

    answer = client.post(
        "/api/v1/knowledge-base/answer",
        headers=headers,
        json={"query": "What is the return window?"},
    )
    assert answer.status_code == 200
    assert "[S1]" in answer.json()["answer"]
    assert answer.json()["citations"][0]["document_id"] == first_id

    unanswered = client.post(
        "/api/v1/knowledge-base/answer",
        headers=headers,
        json={"query": "Which paint color does your supplier use?"},
    )
    assert unanswered.status_code == 200
    assert unanswered.json()["answer"] is None
    assert unanswered.json()["citations"] == []

    document = db_session.get(KnowledgeDocument, UUID(first_id))
    assert document is not None
    assert len(document.chunks) == document.chunk_count
    organization_id = admin["current_organization"]["id"]
    service_file = db_session.execute(
        select(KnowledgeDocument.storage_key).where(KnowledgeDocument.id == UUID(first_id))
    ).scalar_one()
    file_path = settings.upload_directory / service_file
    assert organization_id in service_file
    assert file_path.is_file()
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(KnowledgeChunk)
            .where(KnowledgeChunk.document_id == UUID(first_id))
        )
        == document.chunk_count
    )

    deleted = client.delete(f"/api/v1/knowledge-base/documents/{first_id}", headers=headers)
    assert deleted.status_code == 204
    assert db_session.get(KnowledgeDocument, UUID(first_id)) is None
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(KnowledgeChunk)
            .where(KnowledgeChunk.document_id == UUID(first_id))
        )
        == 0
    )
    assert not file_path.exists()


def test_unsupported_and_malformed_documents_report_errors(client):
    use_test_providers()
    admin = register(client, "upload-errors@example.com", "Northwind")

    unsupported = upload(client, admin, "instructions.docx", b"not supported")
    assert unsupported.status_code == 415
    assert client.get("/api/v1/knowledge-base/documents", headers=bearer(admin)).json() == []

    malformed = upload(client, admin, "broken.pdf", b"%PDF-not a readable pdf", "application/pdf")
    assert malformed.status_code == 202
    doc_id = malformed.json()["id"]
    status_response = client.get(
        f"/api/v1/knowledge-base/documents/{doc_id}",
        headers=bearer(admin),
    )
    assert status_response.status_code == 200
    assert status_response.json()["status"] == "failed"
    assert status_response.json()["processing_error"]


def test_missing_embedding_configuration_is_persisted_as_failed_status(client):
    use_test_providers(MissingEmbeddingProvider())
    admin = register(client, "provider-errors@example.com", "Pine Store")
    response = upload(client, admin, "faq.txt", b"Contact our team for support.")

    assert response.status_code == 202
    detail = client.get(
        f"/api/v1/knowledge-base/documents/{response.json()['id']}", headers=bearer(admin)
    ).json()
    assert detail["status"] == "failed"
    assert "not configured" in detail["processing_error"].lower()

    app.dependency_overrides[get_embedding_provider] = lambda: TestEmbeddingProvider()
    retried = client.post(
        f"/api/v1/knowledge-base/documents/{response.json()['id']}/retry",
        headers=bearer(admin),
    )
    assert retried.status_code == 202
    retried_detail = client.get(
        f"/api/v1/knowledge-base/documents/{response.json()['id']}", headers=bearer(admin)
    )
    assert retried_detail.json()["status"] == "completed"


def test_organization_scope_and_admin_only_mutations(client, db_session: Session):
    use_test_providers()
    admin = register(client, "scope-admin@example.com", "Contoso Retail")
    stranger = register(client, "scope-stranger@example.com", "Fabrikam Shop")
    target_organization_id = stranger["current_organization"]["id"]
    stored = upload(
        client,
        admin,
        "private.md",
        b"Private Contoso return policy: 30 days.",
        "text/markdown",
        organization_id=target_organization_id,
    )
    assert stored.status_code == 202
    document_id = stored.json()["id"]

    stranger_headers = bearer(stranger)
    assert client.get("/api/v1/knowledge-base/documents", headers=stranger_headers).json() == []
    assert (
        client.get(
            f"/api/v1/knowledge-base/documents/{document_id}", headers=stranger_headers
        ).status_code
        == 404
    )
    search = client.post(
        "/api/v1/knowledge-base/search",
        headers=stranger_headers,
        json={"query": "Contoso return policy"},
    )
    assert search.status_code == 200
    assert search.json()["sources"] == []
    assert (
        client.delete(
            f"/api/v1/knowledge-base/documents/{document_id}", headers=stranger_headers
        ).status_code
        == 404
    )

    agent = register(client, "scope-agent@example.com", "Agent Home")
    added = client.post(
        "/api/v1/organizations/current/members",
        headers=bearer(admin),
        json={"email": "scope-agent@example.com", "role": "support_agent"},
    )
    assert added.status_code == 201
    selected = client.post(
        f"/api/v1/organizations/{admin['current_organization']['id']}/select",
        headers=bearer(agent),
    )
    assert selected.status_code == 200
    assert (
        client.delete(
            f"/api/v1/knowledge-base/documents/{document_id}", headers=bearer(selected.json())
        ).status_code
        == 403
    )
    agent_upload = upload(client, selected.json(), "agent.txt", b"Not allowed.")
    assert agent_upload.status_code == 403

    stored_document = db_session.get(KnowledgeDocument, UUID(document_id))
    assert stored_document is not None
    assert str(stored_document.organization_id) == admin["current_organization"]["id"]

    db_session.add(
        KnowledgeChunk(
            organization_id=UUID(target_organization_id),
            document_id=UUID(document_id),
            chunk_index=999,
            content="cross-tenant chunk must be rejected",
            char_start=0,
            char_end=35,
            chunk_metadata={},
            embedding=vector_for("return policy"),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_retrieval_excludes_chunks_from_a_different_embedding_profile(client, db_session: Session):
    use_test_providers()
    admin = register(client, "profile-admin@example.com", "Profile Retail")
    uploaded = upload(
        client,
        admin,
        "profile.md",
        b"Profile Retail accepts eligible returns within 30 days.",
        "text/markdown",
    )
    assert uploaded.status_code == 202
    document = db_session.get(KnowledgeDocument, UUID(uploaded.json()["id"]))
    assert document is not None and document.status == "completed"

    document.embedding_provider = "gemini"
    document.embedding_model = "gemini-embedding-001"
    document.embedding_dimensions = 1536
    db_session.commit()

    response = client.post(
        "/api/v1/knowledge-base/search",
        headers=bearer(admin),
        json={"query": "What is the return period?"},
    )
    assert response.status_code == 200
    assert response.json()["sources"] == []
