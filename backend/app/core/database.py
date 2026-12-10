import logging
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def _get_engine() -> Engine:
    database_url = get_settings().database_url
    if database_url is None:
        raise RuntimeError("Database URL is not configured")

    return create_engine(
        database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=2,
    )


def check_database_connection() -> bool:
    try:
        with _get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        # Do not log the exception text; DB driver errors can include connection details.
        logger.warning("Database readiness check failed (%s)", type(exc).__name__)
        return False
