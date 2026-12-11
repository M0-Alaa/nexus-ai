from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.rag.embeddings import EmbeddingProvider, GeminiEmbeddingProvider
from app.rag.generation import AnswerProvider, GeminiAnswerProvider
from app.rag.service import RAGService
from app.rag.storage import DocumentStorage


def get_embedding_provider(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EmbeddingProvider:
    if settings.embedding_provider == "gemini":
        return GeminiEmbeddingProvider(settings)
    raise ValueError(f"Unsupported embedding provider: {settings.embedding_provider}")


def get_answer_provider(
    settings: Annotated[Settings, Depends(get_settings)],
) -> AnswerProvider:
    if settings.llm_provider == "gemini":
        return GeminiAnswerProvider(settings)
    raise ValueError(f"Unsupported LLM provider: {settings.llm_provider}")


def get_rag_service(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
    answer_provider: Annotated[AnswerProvider, Depends(get_answer_provider)],
) -> RAGService:
    factory = sessionmaker(
        bind=db.get_bind(),
        autoflush=False,
        expire_on_commit=False,
        class_=Session,
    )
    return RAGService(
        session_factory=factory,
        settings=settings,
        storage=DocumentStorage.from_settings(settings),
        embedder=embedder,
        answer_provider=answer_provider,
    )
