# Nexus AI Architecture

## Current service layout

See architecture.mmd for the Mermaid service diagram.

## Application boundaries

- The frontend owns presentation and browser-side navigation.
- FastAPI owns validation, authentication, authorization, business rules, and the API contract.
- PostgreSQL is the persistence layer. pgvector stores chunk embeddings and executes cosine-distance search.
- Uploaded originals are stored under generated organization/document paths in a private local volume. PostgreSQL stores document metadata, processing state, chunks, and vectors.
- Docker Compose provides the local runtime for the web client, API, and database.
- Secrets enter through untracked environment configuration and are never baked into source code or images.

## Phase 2 security model

- Passwords are hashed with Argon2 through pwdlib. Plaintext passwords are never persisted.
- HS256 JWTs are signed with `JWT_SECRET_KEY` and include issuer, audience, expiry, subject, selected organization, token ID, and user auth version.
- Every protected request reloads the active user and checks an active organization membership. The token organization claim alone does not prove membership.
- Tenant endpoints derive organization scope from the verified membership. Request bodies and query parameters cannot override that scope.
- Tenant-owned rows carry `organization_id`; composite foreign keys bind orders, conversations, messages, tickets, and assignments to records in the same organization.
- Database uniqueness, role/status/amount checks, and organization-oriented indexes protect core invariants and common lookups.

## Request flow

Customer or workspace user → React client → versioned FastAPI routes → application services and validated tools → SQLAlchemy repositories → PostgreSQL.

Tenant authorization is part of every Knowledge Base API request. Uploads go through validation, extraction, cleaning, chunking, embedding, and persistence in a FastAPI background task. Search embeds the query and applies an organization filter before pgvector ranking. Cited-answer generation sends only retrieved passages to the configured answer model. The model does not connect directly to the database or filesystem.

## Phase 2 application surface

- Public endpoints: registration and login.
- Protected account/workspace endpoints: profile, logout, organization listing/creation/selection, and Business Admin membership management.
- Protected tenant endpoints: dashboard overview, customer listing/detail, and order listing/detail.
- The React client protects dashboard routes, stores access tokens in session storage, and loads workspace views from the API.
- Compose runs `alembic upgrade head` before starting the API. Demo content is loaded separately by `python -m scripts.seed_demo`.

## Phase 3 Knowledge Base surface

- Business Admins can upload, retry, and delete PDF, TXT, and Markdown documents. All authenticated workspace members can list documents, inspect metadata, search, and request a cited answer.
- `knowledge_documents` records the original filename, private storage key, checksum, size, status, processing error, chunk count, embedding provider, model, and dimensions. `knowledge_chunks` stores chunk text, page and character references, JSON metadata, and a 1,536-dimensional vector.
- Composite foreign keys bind each chunk to a document in the same organization. The API filters by the verified membership organization; request parameters cannot choose another tenant.
- Default chunk settings are 1,200 characters with 180 characters of overlap. Gemini document and query embeddings use distinct retrieval task types and are L2-normalized at 1,536 dimensions. Retrieval matches the document's provider, model, and dimensions to the active embedding profile before ranking, so vectors from different spaces cannot mix. Provider, model, retry bounds, and minimum retrieval similarity are configured through environment variables; production never falls back to synthetic embeddings.
- PostgreSQL uses a cosine HNSW index plus organization/document indexes. SQLite test fixtures use cosine ranking in Python to validate deterministic retrieval behavior; the isolated PostgreSQL suite exercises the pgvector query path.
- The document processor and provider interfaces stay inside the existing FastAPI modular monolith. A durable task queue is not part of this phase.

## Phase 3 API surface

- `GET /api/v1/knowledge-base/documents` lists only documents from the active organization.
- `POST /api/v1/knowledge-base/documents` accepts a multipart file and returns a queued document. The in-process background task updates it to processing, completed, or failed.
- `GET /api/v1/knowledge-base/documents/{document_id}` returns tenant-scoped metadata and status.
- `POST /api/v1/knowledge-base/documents/{document_id}/retry` requeues failed processing; `DELETE` removes the file, document, and associated chunks.
- `POST /api/v1/knowledge-base/search` returns ranked chunks and source metadata without generating an answer.
- `POST /api/v1/knowledge-base/answer` generates a grounded answer when results pass the similarity threshold; the response includes citation labels and source metadata. No answer is generated when no relevant sources are found.

## AI provider boundaries

- `EmbeddingProvider` owns document and query vector generation; `AnswerProvider` owns grounded response generation. The DI factory selects implementations without embedding provider SDK calls in RAG retrieval or document business logic.
- The current implementation uses Google's official `google-genai` SDK. Credentials are loaded by the backend from `GEMINI_API_KEY` and are not sent to the browser.
- Gemini requests use bounded SDK retries with exponential backoff and jitter. After retry exhaustion, provider rate limits become explicit HTTP 429 responses or failed document-processing states.
- The current database has no versioned-vector table: the inspected local database contained no documents or chunks, and a single recorded profile per document is sufficient to prevent mixed-provider retrieval. A future in-place model migration with stored vectors must add staged, versioned embeddings before re-indexing; the active vector and provider metadata must not be replaced partway through that migration.
- The configured free-tier Gemini Developer API can use submitted prompts and outputs to improve Google products. Do not send sensitive, confidential, or personal information to that unpaid service.

## Health contract

- GET /api/v1/health/live confirms that the API process is serving requests.
- GET /api/v1/health/ready checks that the configured database can answer a simple query. It returns HTTP 503 when the database is missing or unavailable.

These endpoints intentionally reveal only service state, not connection details or credentials.
