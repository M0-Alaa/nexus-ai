import re
import unicodedata
from collections.abc import Sequence
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import BusinessAdminMembership, CurrentMembership, unauthorized
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import (
    JWTConfigurationError,
    create_access_token,
    hash_password,
    jwt_signing_key,
    verify_password,
)
from app.db.models import (
    Assistant,
    Organization,
    OrganizationMembership,
    OrganizationRole,
    User,
)
from app.schemas import (
    AuthResponse,
    CurrentUserResponse,
    LoginRequest,
    LogoutResponse,
    MemberAddRequest,
    MemberRoleUpdate,
    OrganizationCreate,
    OrganizationMemberRead,
    OrganizationMembershipRead,
    RegistrationRequest,
    UserRead,
)

router = APIRouter(prefix="/api/v1", tags=["authentication and organizations"])


def normalize_email(email: str) -> str:
    return email.strip().lower()


def organization_slug(name: str) -> str:
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    return slug[:80].strip("-") or "workspace"


def unique_organization_slug(db: Session, name: str) -> str:
    base = organization_slug(name)
    candidate = base
    suffix = 2
    while db.scalar(select(Organization.id).where(Organization.slug == candidate)) is not None:
        candidate = f"{base[:72]}-{suffix}"
        suffix += 1
    return candidate


def memberships_for_user(db: Session, user_id: UUID) -> list[OrganizationMembership]:
    return list(
        db.scalars(
            select(OrganizationMembership)
            .join(OrganizationMembership.organization)
            .options(joinedload(OrganizationMembership.organization))
            .where(
                OrganizationMembership.user_id == user_id,
                OrganizationMembership.is_active.is_(True),
                Organization.is_active.is_(True),
            )
            .order_by(OrganizationMembership.created_at, Organization.name)
        ).all()
    )


def organization_ref(membership: OrganizationMembership) -> OrganizationMembershipRead:
    return OrganizationMembershipRead(
        id=membership.organization.id,
        name=membership.organization.name,
        slug=membership.organization.slug,
        role=OrganizationRole(membership.role),
    )


def auth_response(
    user: User,
    membership: OrganizationMembership,
    memberships: Sequence[OrganizationMembership],
    settings: Settings,
) -> AuthResponse:
    try:
        token, expires_in = create_access_token(
            user_id=user.id,
            organization_id=membership.organization_id,
            auth_version=user.auth_version,
            settings=settings,
        )
    except JWTConfigurationError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication signing is not configured",
        ) from None

    return AuthResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserRead.model_validate(user),
        current_organization=organization_ref(membership),
        organizations=[organization_ref(item) for item in memberships],
    )


@router.post("/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(
    body: RegistrationRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthResponse:
    try:
        jwt_signing_key(settings)
    except JWTConfigurationError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication signing is not configured",
        ) from None

    email = normalize_email(str(body.email))
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    organization = Organization(
        name=body.organization_name.strip(),
        slug=unique_organization_slug(db, body.organization_name),
    )
    user = User(
        email=email,
        full_name=body.full_name.strip(),
        password_hash=hash_password(body.password.get_secret_value()),
    )
    membership = OrganizationMembership(
        organization=organization,
        user=user,
        role=OrganizationRole.BUSINESS_ADMIN.value,
    )
    assistant = Assistant(
        organization=organization,
        name=f"{body.organization_name.strip()} Assistant",
        business_name=body.organization_name.strip(),
        tone="professional",
        language="en",
        welcome_message=f"Welcome to {body.organization_name.strip()}. How can we help?",
        business_rules="",
        human_handoff_enabled=True,
    )
    db.add_all([organization, user, membership, assistant])
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The account or workspace could not be created with those details",
        ) from None

    db.refresh(user)
    db.refresh(membership)
    db.refresh(organization)
    return auth_response(user, membership, [membership], settings)


@router.post("/auth/login", response_model=AuthResponse)
def login(
    body: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthResponse:
    try:
        jwt_signing_key(settings)
    except JWTConfigurationError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication signing is not configured",
        ) from None

    email = normalize_email(str(body.email))
    user = db.scalar(select(User).where(User.email == email))
    password = body.password.get_secret_value()
    if user is None or not user.is_active:
        # Perform an Argon2 verification for unknown accounts to reduce timing-based enumeration.
        from app.core.security import dummy_password_hash

        verify_password(password, dummy_password_hash())
        raise unauthorized()
    if not verify_password(password, user.password_hash):
        raise unauthorized()

    memberships = memberships_for_user(db, user.id)
    if not memberships:
        raise unauthorized()
    return auth_response(user, memberships[0], memberships, settings)


@router.get("/auth/me", response_model=CurrentUserResponse)
def current_user(
    membership: CurrentMembership,
    db: Annotated[Session, Depends(get_db)],
) -> CurrentUserResponse:
    memberships = memberships_for_user(db, membership.user_id)
    return CurrentUserResponse(
        user=UserRead.model_validate(membership.user),
        current_organization=organization_ref(membership),
        organizations=[organization_ref(item) for item in memberships],
    )


@router.post("/auth/logout", response_model=LogoutResponse)
def logout(
    membership: CurrentMembership,
    db: Annotated[Session, Depends(get_db)],
) -> LogoutResponse:
    user = db.get(User, membership.user_id)
    if user is None:
        raise unauthorized()
    user.auth_version += 1
    db.commit()
    return LogoutResponse(logged_out=True)


@router.get("/organizations", response_model=list[OrganizationMembershipRead])
def list_organizations(
    membership: CurrentMembership,
    db: Annotated[Session, Depends(get_db)],
) -> list[OrganizationMembershipRead]:
    return [organization_ref(item) for item in memberships_for_user(db, membership.user_id)]


@router.get("/organizations/current", response_model=OrganizationMembershipRead)
def current_organization(membership: CurrentMembership) -> OrganizationMembershipRead:
    return organization_ref(membership)


@router.post("/organizations", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def create_organization(
    body: OrganizationCreate,
    membership: BusinessAdminMembership,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthResponse:
    organization = Organization(
        name=body.name.strip(),
        slug=unique_organization_slug(db, body.name),
    )
    new_membership = OrganizationMembership(
        organization=organization,
        user_id=membership.user_id,
        role=OrganizationRole.BUSINESS_ADMIN.value,
    )
    assistant = Assistant(
        organization=organization,
        name=f"{body.name.strip()} Assistant",
        business_name=body.name.strip(),
        welcome_message=f"Welcome to {body.name.strip()}. How can we help?",
    )
    db.add_all([organization, new_membership, assistant])
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The workspace could not be created",
        ) from None

    db.refresh(organization)
    db.refresh(new_membership)
    user = db.get(User, membership.user_id)
    if user is None:
        raise unauthorized()
    return auth_response(user, new_membership, memberships_for_user(db, user.id), settings)


@router.post(
    "/organizations/{organization_id}/select",
    response_model=AuthResponse,
)
def select_organization(
    organization_id: UUID,
    membership: CurrentMembership,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthResponse:
    selected = db.scalar(
        select(OrganizationMembership)
        .options(
            joinedload(OrganizationMembership.user),
            joinedload(OrganizationMembership.organization),
        )
        .where(
            OrganizationMembership.user_id == membership.user_id,
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.is_active.is_(True),
            Organization.is_active.is_(True),
        )
        .join(OrganizationMembership.organization)
    )
    if selected is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Workspace not found",
        )
    return auth_response(
        selected.user,
        selected,
        memberships_for_user(db, selected.user_id),
        settings,
    )


@router.get(
    "/organizations/current/members",
    response_model=list[OrganizationMemberRead],
)
def list_members(
    membership: BusinessAdminMembership,
    db: Annotated[Session, Depends(get_db)],
) -> list[OrganizationMemberRead]:
    rows = db.scalars(
        select(OrganizationMembership)
        .options(joinedload(OrganizationMembership.user))
        .where(
            OrganizationMembership.organization_id == membership.organization_id,
            OrganizationMembership.is_active.is_(True),
        )
        .order_by(OrganizationMembership.created_at, OrganizationMembership.user_id)
    ).all()
    return [
        OrganizationMemberRead(
            user_id=row.user_id,
            full_name=row.user.full_name,
            email=row.user.email,
            role=OrganizationRole(row.role),
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post(
    "/organizations/current/members",
    response_model=OrganizationMemberRead,
    status_code=status.HTTP_201_CREATED,
)
def add_member(
    body: MemberAddRequest,
    membership: BusinessAdminMembership,
    db: Annotated[Session, Depends(get_db)],
) -> OrganizationMemberRead:
    email = normalize_email(str(body.email))
    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User account not found; the user must register before joining",
        )
    existing = db.get(
        OrganizationMembership,
        (membership.organization_id, user.id),
    )
    if existing is not None and existing.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The user is already a member of this workspace",
        )

    if existing is not None:
        existing.role = body.role.value
        existing.is_active = True
        row = existing
        db.commit()
    else:
        row = OrganizationMembership(
            organization_id=membership.organization_id,
            user_id=user.id,
            role=body.role.value,
            is_active=True,
        )
        db.add(row)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="The membership could not be created",
            ) from None
    db.refresh(row)
    return OrganizationMemberRead(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=OrganizationRole(row.role),
        created_at=row.created_at,
    )


@router.patch(
    "/organizations/current/members/{user_id}",
    response_model=OrganizationMemberRead,
)
def update_member_role(
    user_id: UUID,
    body: MemberRoleUpdate,
    membership: BusinessAdminMembership,
    db: Annotated[Session, Depends(get_db)],
) -> OrganizationMemberRead:
    _lock_organization(db, membership.organization_id)
    row = db.scalar(
        select(OrganizationMembership)
        .options(joinedload(OrganizationMembership.user))
        .where(
            OrganizationMembership.organization_id == membership.organization_id,
            OrganizationMembership.user_id == user_id,
            OrganizationMembership.is_active.is_(True),
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Workspace member not found")
    if (
        row.role == OrganizationRole.BUSINESS_ADMIN.value
        and body.role != OrganizationRole.BUSINESS_ADMIN
        and _active_admin_count(db, membership.organization_id) <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A workspace must retain at least one Business Admin",
        )
    row.role = body.role.value
    db.commit()
    return OrganizationMemberRead(
        user_id=row.user_id,
        full_name=row.user.full_name,
        email=row.user.email,
        role=OrganizationRole(row.role),
        created_at=row.created_at,
    )


@router.delete(
    "/organizations/current/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_member(
    user_id: UUID,
    membership: BusinessAdminMembership,
    db: Annotated[Session, Depends(get_db)],
) -> None:
    _lock_organization(db, membership.organization_id)
    row = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == membership.organization_id,
            OrganizationMembership.user_id == user_id,
            OrganizationMembership.is_active.is_(True),
        )
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Workspace member not found")
    if (
        row.role == OrganizationRole.BUSINESS_ADMIN.value
        and _active_admin_count(db, membership.organization_id) <= 1
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A workspace must retain at least one Business Admin",
        )
    row.is_active = False
    db.commit()


def _lock_organization(db: Session, organization_id: UUID) -> None:
    db.scalar(select(Organization.id).where(Organization.id == organization_id).with_for_update())


def _active_admin_count(db: Session, organization_id: UUID) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(OrganizationMembership)
            .where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.role == OrganizationRole.BUSINESS_ADMIN.value,
                OrganizationMembership.is_active.is_(True),
            )
        )
        or 0
    )
