from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.models import KnowledgeChunk, KnowledgeDocument
from app.rag.chunking import chunk_pages
from app.rag.embeddings import EmbeddingProvider, validate_embedding
from app.rag.errors import (
    AnswerProviderError,
    AnswerProviderNotConfigured,
    DocumentValidationError,
    EmbeddingProviderError,
    EmbeddingProviderNotConfigured,
)
from app.rag.extractors import extract_document
from app.rag.generation import AnswerProvider
from app.rag.storage import DocumentStorage

logger = logging.getLogger(__name__)


class RAGService:
    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session],
        settings: Settings,
        storage: DocumentStorage,
        embedder: EmbeddingProvider,
        answer_provider: AnswerProvider,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._storage = storage
        self._embedder = embedder
        self._answer_provider = answer_provider

    def process_document(self, organization_id: UUID, document_id: UUID) -> None:
        with self._session_factory() as db:
            document = db.scalar(
                select(KnowledgeDocument).where(
                    KnowledgeDocument.id == document_id,
                    KnowledgeDocument.organization_id == organization_id,
                )
            )
            if document is None:
                return
            document.status = "processing"
            document.processing_error = None
            db.commit()
            filename = document.filename
            storage_key = document.storage_key

            try:
                content = self._storage.read(storage_key)
                pages = extract_document(
                    filename,
                    content,
                    max_pdf_pages=self._settings.max_pdf_pages,
                )
                chunks = chunk_pages(
                    [(page.page_number, page.text) for page in pages],
                    chunk_size=self._settings.document_chunk_size_chars,
                    overlap=self._settings.document_chunk_overlap_chars,
                )
                if not chunks:
                    raise DocumentValidationError("No readable text was found in the document")
                vectors = self._embedder.embed_documents([chunk.content for chunk in chunks])
                if len(vectors) != len(chunks):
                    raise EmbeddingProviderError(
                        "The embedding provider returned an incomplete result."
                    )
                vectors = [validate_embedding(vector) for vector in vectors]

                current = db.scalar(
                    select(KnowledgeDocument).where(
                        KnowledgeDocument.id == document_id,
                        KnowledgeDocument.organization_id == organization_id,
                    )
                )
                if current is None:
                    return
                db.add_all(
                    [
                        KnowledgeChunk(
                            organization_id=organization_id,
                            document_id=document_id,
                            chunk_index=chunk.chunk_index,
                            content=chunk.content,
                            page_number=chunk.page_number,
                            char_start=chunk.char_start,
                            char_end=chunk.char_end,
                            chunk_metadata={"filename": filename},
                            embedding=vector,
                        )
                        for chunk, vector in zip(chunks, vectors, strict=True)
                    ]
                )
                current.status = "completed"
                current.chunk_count = len(chunks)
                current.embedding_provider = self._embedder.provider
                current.embedding_model = self._embedder.model
                current.embedding_dimensions = self._embedder.dimensions
                current.processing_error = None
                db.commit()
            except DocumentValidationError as exc:
                db.rollback()
                self._mark_failed(db, organization_id, document_id, str(exc))
            except EmbeddingProviderNotConfigured:
                db.rollback()
                self._mark_failed(
                    db,
                    organization_id,
                    document_id,
                    "Embedding provider is not configured. Set its API key and retry.",
                )
            except EmbeddingProviderError as exc:
                db.rollback()
                self._mark_failed(db, organization_id, document_id, str(exc))
            except Exception as exc:
                db.rollback()
                logger.error("Document processing failed (%s)", type(exc).__name__)
                self._mark_failed(
                    db,
                    organization_id,
                    document_id,
                    "Document processing failed. Retry the document.",
                )

    @staticmethod
    def _mark_failed(db: Session, organization_id: UUID, document_id: UUID, message: str) -> None:
        document = db.scalar(
            select(KnowledgeDocument).where(
                KnowledgeDocument.id == document_id,
                KnowledgeDocument.organization_id == organization_id,
            )
        )
        if document is None:
            return
        document.status = "failed"
        document.processing_error = message[:500]
        document.chunk_count = 0
        db.commit()

    def retrieve(
        self,
        db: Session,
        organization_id: UUID,
        query: str,
        *,
        top_k: int,
    ) -> list[dict[str, Any]]:
        statement = (
            select(KnowledgeChunk, KnowledgeDocument)
            .join(
                KnowledgeDocument,
                and_(
                    KnowledgeDocument.id == KnowledgeChunk.document_id,
                    KnowledgeDocument.organization_id == KnowledgeChunk.organization_id,
                ),
            )
            .where(
                KnowledgeChunk.organization_id == organization_id,
                KnowledgeDocument.organization_id == organization_id,
                KnowledgeDocument.status == "completed",
                KnowledgeDocument.embedding_provider == self._embedder.provider,
                KnowledgeDocument.embedding_model == self._embedder.model,
                KnowledgeDocument.embedding_dimensions == self._embedder.dimensions,
            )
        )
        if db.get_bind().dialect.name == "postgresql":
            query_vector = validate_embedding(self._embedder.embed_query(query))
            distance = KnowledgeChunk.embedding.cosine_distance(query_vector)
            rows = db.execute(
                statement.add_columns(distance.label("distance"))
                .order_by(distance, KnowledgeChunk.id)
                .limit(top_k)
            ).all()
            candidates = [
                (chunk, document, 1.0 - float(distance_value))
                for chunk, document, distance_value in rows
            ]
        else:
            rows = db.execute(
                statement.order_by(KnowledgeChunk.chunk_index, KnowledgeChunk.id)
            ).all()
            if not rows:
                return []
            query_vector = validate_embedding(self._embedder.embed_query(query))
            candidates = [
                (chunk, document, self._cosine_similarity(chunk.embedding, query_vector))
                for chunk, document in rows
            ]
            candidates.sort(key=lambda item: (-item[2], str(item[0].id)))
            candidates = candidates[:top_k]

        results: list[dict[str, Any]] = []
        for chunk, document, raw_score in candidates:
            score = max(-1.0, min(1.0, raw_score))
            if score < self._settings.rag_min_similarity:
                continue
            location = f", page {chunk.page_number}" if chunk.page_number is not None else ""
            results.append(
                {
                    "chunk_id": chunk.id,
                    "document_id": document.id,
                    "label": f"S{len(results) + 1}",
                    "filename": document.filename,
                    "page_number": chunk.page_number,
                    "chunk_index": chunk.chunk_index,
                    "relevance_score": round(score, 4),
                    "excerpt": chunk.content,
                    "location": location,
                }
            )
        return results

    def answer(
        self,
        db: Session,
        organization_id: UUID,
        query: str,
        *,
        top_k: int,
    ) -> dict[str, Any]:
        sources = self.retrieve(db, organization_id, query, top_k=top_k)
        if not sources:
            return {"query": query, "answer": None, "citations": []}
        answer_sources = [
            {
                "label": source["label"],
                "filename": source["filename"],
                "location": source["location"],
                "content": source["excerpt"],
            }
            for source in sources
        ]
        try:
            generated_answer = self._answer_provider.generate(query, answer_sources)
        except (AnswerProviderError, AnswerProviderNotConfigured):
            raise
        return {"query": query, "answer": generated_answer, "citations": sources}

    @staticmethod
    def _cosine_similarity(left: Sequence[float], right: Sequence[float]) -> float:
        if len(left) != len(right):
            return 0.0
        dot_product = sum(float(a) * float(b) for a, b in zip(left, right, strict=True))
        left_norm = math.sqrt(sum(float(value) ** 2 for value in left))
        right_norm = math.sqrt(sum(float(value) ** 2 for value in right))
        if left_norm == 0.0 or right_norm == 0.0:
            return 0.0
        return dot_product / (left_norm * right_norm)
