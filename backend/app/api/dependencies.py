from collections.abc import Callable
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import JWTConfigurationError, decode_access_token
from app.db.models import OrganizationMembership, OrganizationRole, User

bearer_scheme = HTTPBearer(auto_error=False)


def unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_membership(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrganizationMembership:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized()

    try:
        claims = decode_access_token(credentials.credentials, settings)
        user_id = UUID(str(claims["sub"]))
        organization_id = UUID(str(claims["org_id"]))
        token_version = int(claims["ver"])
    except JWTConfigurationError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication signing is not configured",
        ) from None
    except (jwt.InvalidTokenError, KeyError, TypeError, ValueError):
        raise unauthorized() from None

    user = db.scalar(select(User).where(User.id == user_id, User.is_active.is_(True)))
    if user is None or user.auth_version != token_version:
        raise unauthorized()

    membership = db.scalar(
        select(OrganizationMembership)
        .options(
            joinedload(OrganizationMembership.user),
            joinedload(OrganizationMembership.organization),
        )
        .where(
            OrganizationMembership.user_id == user_id,
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.is_active.is_(True),
        )
    )
    if membership is None or not membership.organization.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Active organization membership is required",
        )
    return membership


CurrentMembership = Annotated[OrganizationMembership, Depends(get_current_membership)]


def require_roles(*allowed_roles: OrganizationRole) -> Callable:
    def dependency(
        membership: CurrentMembership,
    ) -> OrganizationMembership:
        if membership.role not in {role.value for role in allowed_roles}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This action requires a Business Admin role",
            )
        return membership

    return dependency


BusinessAdminMembership = Annotated[
    OrganizationMembership,
    Depends(require_roles(OrganizationRole.BUSINESS_ADMIN)),
]
