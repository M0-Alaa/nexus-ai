# Nexus AI

Nexus AI is a multi-tenant AI customer support platform for businesses. The first target use case is e-commerce support. The project is being built incrementally; this repository currently contains the Phase 1 foundation.

## Current foundation

- React, TypeScript, Vite, and Tailwind CSS frontend.
- FastAPI backend with versioned liveness and database readiness endpoints.
- PostgreSQL image with pgvector available for later retrieval work.
- Docker Compose local runtime.
- Environment templates and ignore rules that keep local secrets out of Git.

Authentication, tenant data, knowledge ingestion, agent workflows, and business operations are planned for later phases and are not represented as complete.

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

Copy .env.example to .env and set POSTGRES_PASSWORD to a unique alphanumeric local value. The tracked example contains no password or API key. The .env file is ignored by Git.

Do not put production credentials in local development files. Provide OPENAI_API_KEY only when a later AI integration requires it, and never commit the value.

## Run with Docker Compose

After setting the local database password:

    docker compose up --build

The services are available at:

- Frontend: http://localhost:5173
- API: http://localhost:8000
- OpenAPI documentation: http://localhost:8000/docs
- Liveness: http://localhost:8000/api/v1/health/live
- Database readiness: http://localhost:8000/api/v1/health/ready

## Run checks locally

Backend tests:

    py -3.12 -m pytest backend/tests

Frontend checks:

    npm --prefix frontend ci
    npm --prefix frontend run lint
    npm --prefix frontend test
    npm --prefix frontend run build

## Architecture and plan

See docs/architecture.md for the service boundaries and health contract. See DEVELOPMENT_PLAN.md for the staged roadmap and Phase 1 exit checks. DEVELOPMENT_PROGRESS.md records completed work, verification, and the next steps.

## Known limitations

The foundation does not yet include user accounts, tenant management, business records, document ingestion, AI providers, or analytics. These are planned in subsequent phases.
