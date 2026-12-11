from __future__ import annotations

import hashlib
import logging
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import BusinessAdminMembership, CurrentMembership
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.db.models import KnowledgeDocument
from app.rag.dependencies import get_rag_service
from app.rag.errors import (
    AnswerProviderError,
    AnswerProviderNotConfigured,
    DocumentValidationError,
    EmbeddingProviderError,
    EmbeddingProviderNotConfigured,
    ProviderRateLimited,
)
from app.rag.extractors import normalized_filename
from app.rag.service import RAGService
from app.rag.storage import DocumentStorage
from app.schemas import (
    KnowledgeAnswerResponse,
    KnowledgeDocumentRead,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/knowledge-base", tags=["knowledge base"])

UploadSettings = Annotated[Settings, Depends(get_settings)]
RagServiceDependency = Annotated[RAGService, Depends(get_rag_service)]
DbSession = Annotated[Session, Depends(get_db)]


def _provider_http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ProviderRateLimited):
        return HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="The AI provider rate limit was reached. Retry the request shortly.",
        )
    if isinstance(exc, (EmbeddingProviderNotConfigured, AnswerProviderNotConfigured)):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        )
    return HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="A configured AI provider could not complete the request.",
    )


def _document_or_404(db: Session, organization_id: UUID, document_id: UUID) -> KnowledgeDocument:
    document = db.scalar(
        select(KnowledgeDocument).where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.organization_id == organization_id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Knowledge document not found")
    return document


@router.get("/documents", response_model=list[KnowledgeDocumentRead])
def list_documents(
    membership: CurrentMembership,
    db: DbSession,
    status_filter: Annotated[
        str | None,
        Query(alias="status", pattern="^(queued|processing|completed|failed)$"),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[KnowledgeDocument]:
    statement = select(KnowledgeDocument).where(
        KnowledgeDocument.organization_id == membership.organization_id
    )
    if status_filter:
        statement = statement.where(KnowledgeDocument.status == status_filter)
    return list(
        db.scalars(
            statement.order_by(KnowledgeDocument.created_at.desc(), KnowledgeDocument.id)
            .limit(limit)
            .offset(offset)
        ).all()
    )


@router.post(
    "/documents",
    response_model=KnowledgeDocumentRead,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File()],
    membership: BusinessAdminMembership,
    db: DbSession,
    settings: UploadSettings,
    rag: RagServiceDependency,
) -> KnowledgeDocument:
    try:
        filename, extension = normalized_filename(file.filename)
    except DocumentValidationError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from None

    accepted_types = {
        ".pdf": {"application/pdf", "application/octet-stream"},
        ".txt": {"text/plain", "application/octet-stream"},
        ".md": {"text/markdown", "text/x-markdown", "text/plain", "application/octet-stream"},
        ".markdown": {"text/markdown", "text/x-markdown", "text/plain", "application/octet-stream"},
    }
    content_type = (file.content_type or "application/octet-stream").split(";", 1)[0].lower()
    if content_type not in accepted_types[extension]:
        raise HTTPException(
            status_code=415, detail="File content type does not match its extension"
        )

    maximum_bytes = settings.max_upload_size_mb * 1024 * 1024
    content = await file.read(maximum_bytes + 1)
    await file.close()
    if len(content) > maximum_bytes:
        raise HTTPException(status_code=413, detail="The file exceeds the configured upload limit")
    if not content:
        raise HTTPException(status_code=422, detail="The document is empty")

    document_id = uuid4()
    organization_id = membership.organization_id
    storage_key = DocumentStorage.key_for(organization_id, document_id, extension)
    storage = DocumentStorage.from_settings(settings)
    try:
        storage.save(storage_key, content)
    except OSError:
        logger.warning("Knowledge document storage failed (%s)", organization_id)
        raise HTTPException(status_code=500, detail="The document could not be saved") from None

    document = KnowledgeDocument(
        id=document_id,
        organization_id=organization_id,
        filename=filename,
        file_extension=extension,
        content_type=content_type,
        file_size_bytes=len(content),
        sha256_checksum=hashlib.sha256(content).hexdigest(),
        storage_key=storage_key,
        status="queued",
    )
    db.add(document)
    try:
        db.commit()
        db.refresh(document)
    except Exception:
        db.rollback()
        storage.delete(storage_key)
        logger.warning("Knowledge document metadata could not be saved")
        raise HTTPException(
            status_code=500, detail="The document could not be registered"
        ) from None

    background_tasks.add_task(rag.process_document, organization_id, document_id)
    return document


@router.get("/documents/{document_id}", response_model=KnowledgeDocumentRead)
def get_document(
    document_id: UUID,
    membership: CurrentMembership,
    db: DbSession,
) -> KnowledgeDocument:
    return _document_or_404(db, membership.organization_id, document_id)


@router.post(
    "/documents/{document_id}/retry",
    response_model=KnowledgeDocumentRead,
    status_code=status.HTTP_202_ACCEPTED,
)
def retry_document(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    membership: BusinessAdminMembership,
    db: DbSession,
    rag: RagServiceDependency,
) -> KnowledgeDocument:
    document = _document_or_404(db, membership.organization_id, document_id)
    if document.status != "failed":
        raise HTTPException(status_code=409, detail="Only failed documents can be retried")
    document.status = "queued"
    document.processing_error = None
    db.commit()
    background_tasks.add_task(rag.process_document, membership.organization_id, document_id)
    return document


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: UUID,
    membership: BusinessAdminMembership,
    db: DbSession,
    settings: UploadSettings,
) -> Response:
    document = _document_or_404(db, membership.organization_id, document_id)
    storage_key = document.storage_key
    db.delete(document)
    db.commit()
    try:
        DocumentStorage.from_settings(settings).delete(storage_key)
    except OSError as exc:
        logger.error("Knowledge document file deletion failed (%s)", type(exc).__name__)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/search", response_model=KnowledgeSearchResponse)
def search_knowledge_base(
    request: KnowledgeSearchRequest,
    membership: CurrentMembership,
    db: DbSession,
    rag: RagServiceDependency,
    settings: UploadSettings,
) -> KnowledgeSearchResponse:
    top_k = request.top_k or settings.rag_default_top_k
    if top_k > settings.rag_max_top_k:
        raise HTTPException(
            status_code=422, detail="Requested result count exceeds the configured limit"
        )
    try:
        sources = rag.retrieve(db, membership.organization_id, request.query, top_k=top_k)
    except (EmbeddingProviderError, EmbeddingProviderNotConfigured) as exc:
        raise _provider_http_error(exc) from None
    return KnowledgeSearchResponse(query=request.query, sources=sources)


@router.post("/answer", response_model=KnowledgeAnswerResponse)
def answer_from_knowledge_base(
    request: KnowledgeSearchRequest,
    membership: CurrentMembership,
    db: DbSession,
    rag: RagServiceDependency,
    settings: UploadSettings,
) -> KnowledgeAnswerResponse:
    top_k = request.top_k or settings.rag_default_top_k
    if top_k > settings.rag_max_top_k:
        raise HTTPException(
            status_code=422, detail="Requested result count exceeds the configured limit"
        )
    try:
        result = rag.answer(db, membership.organization_id, request.query, top_k=top_k)
    except (
        AnswerProviderError,
        AnswerProviderNotConfigured,
        EmbeddingProviderError,
        EmbeddingProviderNotConfigured,
    ) as exc:
        raise _provider_http_error(exc) from None
    return KnowledgeAnswerResponse(**result)
