import os
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.db.base import Base
from app.main import app


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        database_url=SecretStr("sqlite://"),
        jwt_secret_key=SecretStr("unit-test-signing-key-that-is-never-used-outside-tests"),
        jwt_access_token_expire_minutes=15,
        upload_directory=tmp_path / "uploads",
    )


@pytest.fixture
def db_session() -> Iterator[Session]:
    test_database_url = os.environ.get("TEST_DATABASE_URL")
    if test_database_url:
        parsed_url = make_url(test_database_url)
        if parsed_url.database is None or not parsed_url.database.endswith("_test"):
            raise RuntimeError("TEST_DATABASE_URL database name must end in _test")
        if parsed_url.host not in {"localhost", "127.0.0.1", "::1", "db"}:
            raise RuntimeError("TEST_DATABASE_URL must point to a local test PostgreSQL server")
        engine = create_engine(test_database_url, pool_pre_ping=True)
        if engine.dialect.name != "postgresql":
            raise RuntimeError("TEST_DATABASE_URL must use PostgreSQL when configured")
        with engine.begin() as connection:
            connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(engine, "connect")
        def enable_sqlite_foreign_keys(connection: Any, record: Any) -> None:
            del record
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        yield session
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client(db_session: Session, settings: Settings) -> Iterator[TestClient]:
    def override_db() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
