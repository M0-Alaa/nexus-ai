# Development Progress

## Phase 1: Foundation

**Status:** Complete

Completed:
- Inspected the repository; the GitHub repository was empty before initialization.
- Verified Python 3.12.7 and pip 24.2 through the Python launcher, Node.js 26.15.0, npm 11.21.3, Git 2.56.1, Docker Engine 29.10.1, and Docker Compose 5.8.1.
- Verified authenticated GitHub access and configured the local origin.
- Installed and verified the eight requested VS Code extensions.
- Added the repository ignore rules, environment template, implementation plan, architecture diagram, README, and progress record.
- Added the FastAPI health API, React/TypeScript frontend shell, PostgreSQL/pgvector Compose service, and Dockerfiles.

Verification:
- Backend: 3 health tests passed; Ruff reported all checks passed.
- Frontend: lint passed, 1 Vitest test passed, and the production build passed.
- npm audit reported 0 vulnerabilities.
- Docker Compose configuration validated and all three services started; the database and backend reported healthy.
- API liveness returned alive; database readiness returned ready; frontend returned HTTP 200.
- PostgreSQL confirmed that the pgvector extension is available.
- The local .env file is Git-ignored; tracked files use blank environment placeholders only.

Known environment detail:
- The default Python command resolves to a broken Python 3.11 installation. Use the verified Python 3.12 interpreter with the Windows launcher when creating the project virtual environment.
- Git commands in this workspace require a repository-scoped safe-directory option because the sandbox and Windows account have different ownership identities.
- Starlette emits a deprecation warning for its current httpx-based TestClient; tests pass. Revisit the test client when upgrading the framework stack.

## Phase 2: Core Application

**Status:** Complete

Completed:
- Added typed SQLAlchemy 2 models and relationships for organizations, users, memberships, assistant profiles, customers, products, orders, conversations, messages, and support tickets.
- Added the initial Alembic migration with tenant-safe composite foreign keys, uniqueness constraints, status/role/amount checks, and organization-oriented indexes.
- Added Argon2 password hashing, HS256 JWT authentication, login, registration, logout/revocation, workspace selection, and membership lifecycle endpoints.
- Enforced active organization membership on every protected request; tenant data queries derive scope from the authenticated membership.
- Added Business Admin and Support Agent permissions, last-admin safeguards, workspace creation, and membership management.
- Added protected React routes and a responsive dashboard with workspace selector, profile menu, overview metrics, customer/order views, and workspace/member management.
- Added repeatable Northstar Outfitters seed data. Demo passwords are configured only in the Git-ignored `.env` file.
- Compose now runs Alembic migrations before starting the API. Updated README and architecture documentation.

Verification:
- Backend: 17 tests passed using isolated in-memory SQLite fixtures; Ruff passed.
- Frontend: ESLint passed, 4 Vitest tests passed, and the production build passed.
- PostgreSQL migration `50b381b0351a` applied; Alembic detected no schema drift.
- Demo seed loaded 24 customers, 12 products, 36 orders, 10 conversations, and 2 support tickets. Repeated seeding is covered by an idempotency test.
- Compose database and backend report healthy; `/login`, API liveness, and API readiness returned HTTP 200.
- Read-only demo API checks confirmed both demo logins, workspace data access, and Support Agent denial of the admin-only membership endpoint.
- `npm audit` reported 0 vulnerabilities; `pip-audit` reported no known vulnerabilities after upgrading pytest to the fixed 9.x range.
- `.env` remains Git-ignored; no credentials are included in tracked examples or source.

Known limitations:
- Conversation/ticket models and dashboard metrics exist, but operational conversation and ticket endpoints/screens remain future work.
- Workspace members must register before a Business Admin can add them; invitations, password recovery, and refresh tokens are not implemented.
- Starlette emits a TestClient deprecation warning for the current httpx integration; tests pass.

Next:
- Phase 3: RAG Pipeline and Knowledge Base.

## Phase 3: RAG Pipeline and Knowledge Base

**Status:** Complete

Completed:
- Added tenant-owned knowledge documents and chunks with composite same-organization foreign keys, status/file/chunk checks, organization indexes, and a pgvector cosine HNSW index.
- Added Alembic migration `d23fe6517abc` to install the vector extension and create the document/chunk tables.
- Added validated PDF, TXT, and Markdown uploads; PDF page extraction; UTF-8 validation; normalized text cleaning; configurable character chunking; and overlap defaults of 180 characters in 1,200-character chunks.
- Added private organization/document-scoped local file storage on the Docker `uploads-data` volume. Filenames are metadata only; storage keys are generated by the backend.
- Added configurable real embedding providers (`openai` and OpenAI-compatible) and model/base URL settings. Production code makes provider requests and rejects invalid vector dimensions; it has no synthetic-vector fallback.
- Added queued, processing, completed, and failed states; safe processing error messages; admin retry and deletion; and database cascade deletion for associated chunks.
- Added organization-scoped pgvector cosine search, a configurable minimum similarity, source/page/chunk citations, and grounded answer generation that abstains when no relevant passages are found.
- Added Business Admin upload/retry/delete permissions, Support Agent read/search permissions, tenant-scoped endpoints, and a responsive Knowledge Base page with upload, status, document details, delete/retry, search, and cited-answer views.
- Added three fictional demo policies/FAQ documents in `docs/demo-documents/` and updated environment templates, Compose, architecture, README, and progress documentation.

Verification:
- Backend: 24 tests passed on isolated in-memory SQLite and disposable PostgreSQL/pgvector databases; coverage includes extraction, chunking, provider failure/retry, retrieval ranking/threshold, citations, role permissions, organization isolation, database constraints, and deletion. Ruff passed.
- Alembic upgrade and `alembic check` passed on the disposable PostgreSQL database. Compose applied migration `d23fe6517abc` to the development database; `alembic check` reports no schema drift.
- Frontend: ESLint passed, 6 Vitest tests passed, and the production build passed.
- Docker Compose database and backend report healthy; frontend route `/knowledge-base` and API readiness returned HTTP 200. OpenAPI lists all Knowledge Base routes.
- `pip check` passed; `pip-audit` found no known vulnerabilities in production or development dependencies; `npm audit` found 0 vulnerabilities.
- Test uploads and database records used isolated temporary storage/databases. The disposable PostgreSQL test container was removed.
- `.env` remains ignored. `OPENAI_API_KEY` was not configured, so no live external embedding or answer-generation request was made; provider failures and retry are covered by tests.

Known limitations:
- Document processing runs in an in-process FastAPI background task. A process restart can interrupt a running job; failed documents can be retried from the Knowledge Base page.
- Live OpenAI embeddings and answer generation require provider credentials in `.env` or a secret manager. Until configured, uploads fail with a visible configuration status; no vectors are fabricated.
- LangGraph orchestration, multi-agent workflows, and conversation/ticket operations remain future phases.

Next:
- Phase 4 has not started.
