# Nexus AI Architecture

## Phase 1 service layout

See architecture.mmd for the Mermaid service diagram.

## Application boundaries

- The frontend owns presentation and browser-side navigation.
- FastAPI owns validation, authorization, business rules, and the API contract.
- PostgreSQL is the persistence layer. The Phase 1 image includes pgvector so later RAG work does not require a database replacement.
- Docker Compose provides the local runtime for the web client, API, and database.
- Secrets enter through untracked environment configuration and are never baked into source code or images.

## Planned request flow

Customer or workspace user → React client → versioned FastAPI routes → application services and validated tools → SQLAlchemy repositories → PostgreSQL.

The AI orchestration, RAG, business tools, and tenant authorization will be introduced in later phases behind backend interfaces. The model will not connect directly to the database or filesystem.

## Health contract

- GET /api/v1/health/live confirms that the API process is serving requests.
- GET /api/v1/health/ready checks that the configured database can answer a simple query. It returns HTTP 503 when the database is missing or unavailable.

These endpoints intentionally reveal only service state, not connection details or credentials.
