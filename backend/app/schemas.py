from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
)

from app.db.models import OrganizationRole


class RegistrationRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: SecretStr
    organization_name: str = Field(min_length=2, max_length=160)

    @field_validator("full_name", "organization_name")
    @classmethod
    def normalize_display_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Must contain at least two non-space characters")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()
        if len(password) < 12:
            raise ValueError("Password must contain at least 12 characters")
        if len(password.encode("utf-8")) > 1024:
            raise ValueError("Password is too long")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: SecretStr

    @field_validator("password")
    @classmethod
    def validate_password_size(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().encode("utf-8")) > 1024:
            raise ValueError("Password is too long")
        return value


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Workspace name must contain at least two non-space characters")
        return cleaned


class UserRead(BaseModel):
    id: UUID
    full_name: str
    email: EmailStr

    model_config = ConfigDict(from_attributes=True)


class OrganizationMembershipRead(BaseModel):
    id: UUID
    name: str
    slug: str
    role: OrganizationRole


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserRead
    current_organization: OrganizationMembershipRead
    organizations: list[OrganizationMembershipRead]


class CurrentUserResponse(BaseModel):
    user: UserRead
    current_organization: OrganizationMembershipRead
    organizations: list[OrganizationMembershipRead]


class MessageResponse(BaseModel):
    message: str


class LogoutResponse(BaseModel):
    logged_out: bool


class MemberAddRequest(BaseModel):
    email: EmailStr
    role: OrganizationRole = OrganizationRole.SUPPORT_AGENT


class MemberRoleUpdate(BaseModel):
    role: OrganizationRole


class OrganizationMemberRead(BaseModel):
    user_id: UUID
    full_name: str
    email: EmailStr
    role: OrganizationRole
    created_at: datetime


class CustomerRead(BaseModel):
    id: UUID
    full_name: str
    email: EmailStr
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrderRead(BaseModel):
    id: UUID
    order_number: str
    customer_name: str
    status: str
    total_amount: Decimal
    currency: str
    created_at: datetime


class KnowledgeDocumentRead(BaseModel):
    id: UUID
    filename: str
    file_extension: str
    content_type: str
    file_size_bytes: int
    status: Literal["queued", "processing", "completed", "failed"]
    processing_error: str | None
    chunk_count: int
    embedding_provider: str | None
    embedding_model: str | None
    embedding_dimensions: int | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    top_k: int | None = Field(default=None, ge=1, le=50)

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Query must contain non-space characters")
        return cleaned


class KnowledgeCitation(BaseModel):
    chunk_id: UUID
    document_id: UUID
    label: str
    filename: str
    page_number: int | None
    chunk_index: int
    relevance_score: float
    excerpt: str


class KnowledgeSearchResponse(BaseModel):
    query: str
    sources: list[KnowledgeCitation]


class KnowledgeAnswerResponse(BaseModel):
    query: str
    answer: str | None
    citations: list[KnowledgeCitation]


class DashboardOverview(BaseModel):
    customers: int
    orders: int
    conversations: int
    active_conversations: int
    resolved_conversations: int
    escalated_conversations: int
    open_tickets: int
