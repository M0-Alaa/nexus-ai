import secrets
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from uuid import UUID, uuid4

import jwt
from pwdlib import PasswordHash
from pwdlib.exceptions import PwdlibError

from app.core.config import Settings

JWT_ALGORITHM = "HS256"
JWT_ISSUER = "nexus-ai"
JWT_AUDIENCE = "nexus-ai-api"
_password_hash = PasswordHash.recommended()


class JWTConfigurationError(RuntimeError):
    """Raised when no suitably strong JWT signing key is configured."""


def jwt_signing_key(settings: Settings) -> str:
    configured_key = settings.jwt_secret_key
    if configured_key is None:
        raise JWTConfigurationError("JWT_SECRET_KEY is not configured")
    key = configured_key.get_secret_value()
    if len(key.encode("utf-8")) < 32:
        raise JWTConfigurationError("JWT_SECRET_KEY must contain at least 32 bytes")
    return key


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hash.verify(password, password_hash)
    except (PwdlibError, ValueError):
        return False


@lru_cache(maxsize=1)
def dummy_password_hash() -> str:
    return _password_hash.hash(secrets.token_urlsafe(32))


def create_access_token(
    *,
    user_id: UUID,
    organization_id: UUID,
    auth_version: int,
    settings: Settings,
) -> tuple[str, int]:
    expires_in = settings.jwt_access_token_expire_minutes * 60
    now = datetime.now(UTC)
    claims = {
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "sub": str(user_id),
        "org_id": str(organization_id),
        "ver": auth_version,
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
        "jti": str(uuid4()),
    }
    token = jwt.encode(claims, jwt_signing_key(settings), algorithm=JWT_ALGORITHM)
    return token, expires_in


def decode_access_token(token: str, settings: Settings) -> dict[str, object]:
    return jwt.decode(
        token,
        jwt_signing_key(settings),
        algorithms=[JWT_ALGORITHM],
        issuer=JWT_ISSUER,
        audience=JWT_AUDIENCE,
        options={
            "require": ["aud", "exp", "iat", "iss", "jti", "org_id", "sub", "ver"],
        },
    )
