# Nexus AI Architecture

## Current service layout

See architecture.mmd for the Mermaid service diagram.

## Application boundaries

- The frontend owns presentation and browser-side navigation.
- FastAPI owns validation, authentication, authorization, business rules, and the API contract.
- PostgreSQL is the persistence layer. The Phase 1 image includes pgvector so later RAG work does not require a database replacement.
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

Tenant authorization is part of the current API. AI orchestration, RAG, and business tools remain later phases behind backend interfaces. The model will not connect directly to the database or filesystem.

## Phase 2 application surface

- Public endpoints: registration and login.
- Protected account/workspace endpoints: profile, logout, organization listing/creation/selection, and Business Admin membership management.
- Protected tenant endpoints: dashboard overview, customer listing/detail, and order listing/detail.
- The React client protects dashboard routes, stores access tokens in session storage, and loads workspace views from the API.
- Compose runs `alembic upgrade head` before starting the API. Demo content is loaded separately by `python -m scripts.seed_demo`.

## Health contract

- GET /api/v1/health/live confirms that the API process is serving requests.
- GET /api/v1/health/ready checks that the configured database can answer a simple query. It returns HTTP 503 when the database is missing or unavailable.

These endpoints intentionally reveal only service state, not connection details or credentials.
