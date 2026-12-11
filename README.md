# Nexus AI

Nexus AI is a multi-tenant AI customer support platform for businesses. The first target use case is e-commerce support. The repository includes the Phase 1 foundation and Phase 2 core application.

## Current application

- React, TypeScript, Vite, and Tailwind CSS frontend with protected dashboard, customer, order, and workspace routes.
- FastAPI API with registration, login, Argon2 password hashing, short-lived JWT access tokens, workspace membership, and role checks.
- SQLAlchemy 2 models and Alembic migrations for organizations, members, assistants, customers, products, orders, conversations, messages, and support tickets.
- PostgreSQL with pgvector available for later retrieval work.
- Tenant-aware request queries and composite foreign keys that prevent cross-workspace relationships.
- Docker Compose applies migrations at backend startup; demo data is loaded explicitly with the seed command.
- Environment templates and ignore rules that keep local credentials out of Git.

RAG, AI orchestration, and conversation/ticket operations remain future phases.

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

Do not put production credentials in local development files. Provide OPENAI_API_KEY only when a later AI integration requires it, and never commit the value.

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

See docs/architecture.md for the service boundaries, security model, and health contract. See DEVELOPMENT_PLAN.md for the staged roadmap and DEVELOPMENT_PROGRESS.md for completed work and verification.

## Known limitations

- Conversation and ticket data are modeled and included in workspace metrics, but operational endpoints and screens are not part of Phase 2.
- Teammates must register before a Business Admin can add them; email invitations and password recovery are not implemented.
- JWTs are short lived and can be revoked by logout, but there is no refresh-token flow.
- The browser stores the access token in `sessionStorage`; the frontend clears it on logout and validates it on app startup.
- No AI provider or RAG workflow is active yet.
