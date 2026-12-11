# Nexus AI

Nexus AI is a multi-tenant AI customer support platform for businesses. The first target use case is e-commerce support. The repository includes the Phase 1 foundation, Phase 2 core application, and Phase 3 RAG knowledge base.

## Current application

- React, TypeScript, Vite, and Tailwind CSS frontend with protected dashboard, customer, order, workspace, and Knowledge Base routes.
- FastAPI API with registration, login, Argon2 password hashing, short-lived JWT access tokens, workspace membership, and role checks.
- SQLAlchemy 2 models and Alembic migrations for organizations, members, assistants, customers, products, orders, conversations, messages, support tickets, knowledge documents, and vector chunks.
- A tenant-scoped RAG pipeline for PDF, TXT, and Markdown documents, with local private file storage, configurable chunking, real provider-generated embeddings, pgvector cosine search, and cited answers.
- Tenant-aware request queries and composite foreign keys that prevent cross-workspace relationships.
- Docker Compose applies migrations at backend startup; demo data is loaded explicitly with the seed command.
- Environment templates and ignore rules that keep local credentials out of Git.

LangGraph agent orchestration and conversation/ticket operations remain future phases.

## Technology

- Frontend: React, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, React Hook Form, Zod, Lucide, and Recharts.
- Backend: Python 3.12+, FastAPI, Pydantic Settings, SQLAlchemy 2, psycopg, and Uvicorn.
- Database: PostgreSQL with pgvector.
- Local runtime: Docker Compose.

## Local environment

Install Python 3.12 or later, Node.js LTS with npm, Git, and Docker Desktop with Compose. Python 3.12.7, Node.js 26.15.0, npm 11.21.3, Git 2.56.1, and Docker Compose 5.8.1 were verified during setup.

The Windows Python launcher has a working Python 3.12 interpreter even though the default Python 3.11 command is broken on this machine. Create the virtual environment explicitly with:

    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -r backend/requirements-dev.txt

## Environment configuration

Copy .env.example to .env and set a unique database password, a 32-byte JWT signing key, and demo account passwords. The tracked example contains blank secret placeholders. The local `.env` is ignored by Git. Never commit `.env`, API keys, passwords, or other credentials.

Keep provider credentials in the ignored `.env` file or a secret manager. The backend uses `GEMINI_API_KEY` for both Gemini generation and embeddings. Defaults are stable `gemini-3.8-flash` generation and `gemini-embedding-001` embeddings at 1,536 L2-normalized dimensions. Google's published pricing currently lists standard text generation and embedding input for these models as free-tier eligible; actual quotas vary by model and Google project, so check the project's active limits in AI Studio. The SDK retries transient rate-limit and service errors at most three times with bounded exponential backoff and jitter. Credentials are only passed to the backend; never commit a key.

The free Gemini Developer API is an unpaid service: Google may use submitted prompts, documents, and responses to improve its products, and human reviewers may process them. Do not upload sensitive, confidential, or personal information. Google's terms also require paid services for API clients made available to users in the EEA, Switzerland, or the UK. Review the current [Gemini API terms](https://ai.google.dev/gemini-api/terms), [pricing](https://ai.google.dev/gemini-api/docs/pricing), and [project rate limits](https://ai.google.dev/gemini-api/docs/rate-limits) before use.

Chunking defaults to 1,200 characters with 180 characters of overlap. Uploads are limited to 10 MB and 250 PDF pages by default. These limits and the upload directory can be changed through the environment variables in `.env.example`.

## Run with Docker Compose

After configuring local secrets:

    docker compose up --build --wait
    docker compose exec backend python -m scripts.seed_demo

The services are available at:

- Frontend: http://localhost:5173
- API: http://localhost:8000
- OpenAPI documentation: http://localhost:8000/docs
- Liveness: http://localhost:8000/api/v1/health/live
- Database readiness: http://localhost:8000/api/v1/health/ready

The demo users are `admin@northstar-outfitters.demo` (Business Admin) and `support@northstar-outfitters.demo` (Support Agent). Their passwords are held only in the ignored local `.env` file. The seed is repeatable and does not replace an existing user password.

After configuring Gemini access in `.env`, sign in as the demo admin and upload the sample policies in [docs/demo-documents](docs/demo-documents). The Knowledge Base page shows processing status and errors, supports retry and deletion, and can test retrieval or generate a response with source citations. Original files stay in the private Docker `uploads-data` volume; only document metadata and chunks are stored in PostgreSQL.

To run the real Gemini provider smoke test, configure `GEMINI_API_KEY` in `.env`, then set `RUN_GEMINI_INTEGRATION=1` and `TEST_DATABASE_URL` in the test process. The test database must be a separate local PostgreSQL/pgvector database whose name ends with `_test`; it creates and drops isolated test tables and sends only fictional sample text to Gemini. In PowerShell, set the two test variables for the current process, then run `\.venv\Scripts\python.exe -m pytest backend/tests/test_gemini_live.py -m gemini_live -v` from the repository root. The test covers live embeddings, stored vector dimensions, semantic retrieval, grounded citations, abstention, organization isolation, and deletion. It is skipped unless all three prerequisites are present.

The backend endpoints are documented in OpenAPI at `/docs`. The protected Knowledge Base API includes `GET/POST /api/v1/knowledge-base/documents`, document detail/retry/delete routes, `POST /api/v1/knowledge-base/search`, and `POST /api/v1/knowledge-base/answer`.

## Authentication and tenant access

- Register at `/register` to create a user, workspace, assistant profile, and Business Admin membership.
- Sign in at `/login`. The API returns an HS256 JWT with issuer, audience, expiry, user ID, workspace ID, and auth version.
- Each protected API request checks the current user and active membership in PostgreSQL. The workspace selector requests a new token only after the backend confirms membership.
- Customer and order queries use the authenticated membership’s workspace ID. Frontend-supplied workspace IDs never define data scope.
- Business Admins can create workspaces and manage membership. Adding a teammate requires an existing account; removing membership blocks access on the next request.
- Access tokens last 30 minutes by default. Signing key and expiry are configurable through environment variables.

## Run checks locally

Backend tests:

    .\.venv\Scripts\python.exe -m pytest backend/tests
    .\.venv\Scripts\python.exe -m ruff check backend/app backend/tests backend/scripts backend/alembic

Frontend checks:

    npm --prefix frontend ci
    npm --prefix frontend run lint
    npm --prefix frontend test
    npm --prefix frontend run build

## Architecture and plan

See docs/architecture.md for the service boundaries, security model, RAG pipeline, and health contract. See DEVELOPMENT_PLAN.md for the staged roadmap and DEVELOPMENT_PROGRESS.md for completed work and verification.

## Known limitations

- Conversation and ticket data are modeled and included in workspace metrics, but operational endpoints and screens are not part of Phase 2.
- Teammates must register before a Business Admin can add them; email invitations and password recovery are not implemented.
- JWTs are short lived and can be revoked by logout, but there is no refresh-token flow.
- The browser stores the access token in `sessionStorage`; the frontend clears it on logout and validates it on app startup.
- A Gemini key is not included. Until `GEMINI_API_KEY` is configured, document processing records a retryable failed status and answer generation returns a provider configuration error; no vector or response is fabricated. Free-tier Google AI Studio/Gemini Developer API data handling may allow submitted prompts and responses to be used to improve Google products and reviewed by humans. Do not submit sensitive, confidential, or personal data to that unpaid service. Google's terms restrict free-tier API clients serving users in the EEA, Switzerland, or the UK.
- Processing runs as an in-process FastAPI background task. A process restart can interrupt an in-flight document; retry failed documents from the Knowledge Base page. A durable queue is outside this phase.
- There is no LangGraph orchestration or customer conversation workflow yet.
