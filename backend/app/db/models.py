from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    and_,
    func,
)
from sqlalchemy.orm import Mapped, foreign, mapped_column, relationship

from app.db.base import Base

VECTOR_DIMENSIONS = 1536


class OrganizationRole(StrEnum):
    BUSINESS_ADMIN = "business_admin"
    SUPPORT_AGENT = "support_agent"


class RecordStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    ESCALATED = "escalated"
    CLOSED = "closed"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Organization(TimestampMixin, Base):
    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    memberships: Mapped[list[OrganizationMembership]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    assistant: Mapped[Assistant | None] = relationship(
        back_populates="organization", cascade="all, delete-orphan", uselist=False
    )
    customers: Mapped[list[Customer]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    products: Mapped[list[Product]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    orders: Mapped[list[Order]] = relationship(back_populates="organization")
    conversations: Mapped[list[Conversation]] = relationship(back_populates="organization")
    tickets: Mapped[list[SupportTicket]] = relationship(back_populates="organization")
    knowledge_documents: Mapped[list[KnowledgeDocument]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    auth_version: Mapped[int] = mapped_column(default=0, nullable=False)

    memberships: Mapped[list[OrganizationMembership]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class OrganizationMembership(TimestampMixin, Base):
    __tablename__ = "organization_memberships"
    __table_args__ = (
        CheckConstraint(
            "role IN ('business_admin', 'support_agent')",
            name="ck_organization_memberships_role",
        ),
        Index("ix_organization_memberships_user_id", "user_id"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    organization: Mapped[Organization] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(back_populates="memberships")
    assigned_conversations: Mapped[list[Conversation]] = relationship(
        back_populates="assigned_membership",
        primaryjoin=lambda: and_(
            OrganizationMembership.organization_id == Conversation.organization_id,
            OrganizationMembership.user_id == foreign(Conversation.assigned_user_id),
        ),
        foreign_keys=lambda: [Conversation.assigned_user_id],
    )
    assigned_tickets: Mapped[list[SupportTicket]] = relationship(
        back_populates="assigned_membership",
        primaryjoin=lambda: and_(
            OrganizationMembership.organization_id == SupportTicket.organization_id,
            OrganizationMembership.user_id == foreign(SupportTicket.assigned_user_id),
        ),
        foreign_keys=lambda: [SupportTicket.assigned_user_id],
    )


class Assistant(TimestampMixin, Base):
    __tablename__ = "assistants"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_assistants_organization_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    business_name: Mapped[str] = mapped_column(String(160), nullable=False)
    tone: Mapped[str] = mapped_column(String(40), nullable=False, default="professional")
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    welcome_message: Mapped[str] = mapped_column(Text, nullable=False)
    business_rules: Mapped[str] = mapped_column(Text, nullable=False, default="")
    human_handoff_enabled: Mapped[bool] = mapped_column(default=True, nullable=False)

    organization: Mapped[Organization] = relationship(back_populates="assistant")


class Customer(TimestampMixin, Base):
    __tablename__ = "customers"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_customers_organization_id"),
        UniqueConstraint("organization_id", "email", name="uq_customers_organization_email"),
        Index("ix_customers_organization_name", "organization_id", "full_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)

    organization: Mapped[Organization] = relationship(back_populates="customers")
    orders: Mapped[list[Order]] = relationship(
        back_populates="customer",
        primaryjoin=lambda: and_(
            Customer.id == foreign(Order.customer_id),
            Customer.organization_id == Order.organization_id,
        ),
        foreign_keys=lambda: [Order.customer_id],
    )
    conversations: Mapped[list[Conversation]] = relationship(
        back_populates="customer",
        primaryjoin=lambda: and_(
            Customer.id == foreign(Conversation.customer_id),
            Customer.organization_id == Conversation.organization_id,
        ),
        foreign_keys=lambda: [Conversation.customer_id],
    )
    tickets: Mapped[list[SupportTicket]] = relationship(
        back_populates="customer",
        primaryjoin=lambda: and_(
            Customer.id == foreign(SupportTicket.customer_id),
            Customer.organization_id == SupportTicket.organization_id,
        ),
        foreign_keys=lambda: [SupportTicket.customer_id],
    )


class Product(TimestampMixin, Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_products_organization_id"),
        UniqueConstraint("organization_id", "sku", name="uq_products_organization_sku"),
        CheckConstraint("price >= 0", name="ck_products_price_nonnegative"),
        Index("ix_products_organization_name", "organization_id", "name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    sku: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    organization: Mapped[Organization] = relationship(back_populates="products")
    order_items: Mapped[list[OrderItem]] = relationship(
        back_populates="product",
        primaryjoin=lambda: and_(
            Product.id == foreign(OrderItem.product_id),
            Product.organization_id == OrderItem.organization_id,
        ),
        foreign_keys=lambda: [OrderItem.product_id],
    )


class Order(TimestampMixin, Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_orders_organization_id"),
        UniqueConstraint("organization_id", "order_number", name="uq_orders_organization_number"),
        ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            ["customers.organization_id", "customers.id"],
            name="fk_orders_customer_same_organization",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'shipped', 'delivered', 'cancelled')",
            name="ck_orders_status",
        ),
        CheckConstraint("total_amount >= 0", name="ck_orders_total_nonnegative"),
        Index("ix_orders_organization_created", "organization_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    order_number: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")

    organization: Mapped[Organization] = relationship(back_populates="orders")
    customer: Mapped[Customer] = relationship(
        back_populates="orders",
        primaryjoin=lambda: and_(
            Customer.id == foreign(Order.customer_id),
            Customer.organization_id == Order.organization_id,
        ),
        foreign_keys=lambda: [Order.customer_id],
    )
    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        primaryjoin=lambda: and_(
            Order.id == foreign(OrderItem.order_id),
            Order.organization_id == OrderItem.organization_id,
        ),
        foreign_keys=lambda: [OrderItem.order_id],
    )


class OrderItem(TimestampMixin, Base):
    __tablename__ = "order_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "order_id"],
            ["orders.organization_id", "orders.id"],
            name="fk_order_items_order_same_organization",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["organization_id", "product_id"],
            ["products.organization_id", "products.id"],
            name="fk_order_items_product_same_organization",
            ondelete="RESTRICT",
        ),
        CheckConstraint("quantity > 0", name="ck_order_items_quantity_positive"),
        CheckConstraint("unit_price >= 0", name="ck_order_items_price_nonnegative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    order_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    product_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    quantity: Mapped[int] = mapped_column(nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)

    order: Mapped[Order] = relationship(
        back_populates="items",
        primaryjoin=lambda: and_(
            Order.id == foreign(OrderItem.order_id),
            Order.organization_id == OrderItem.organization_id,
        ),
        foreign_keys=lambda: [OrderItem.order_id],
    )
    product: Mapped[Product] = relationship(
        back_populates="order_items",
        primaryjoin=lambda: and_(
            Product.id == foreign(OrderItem.product_id),
            Product.organization_id == OrderItem.organization_id,
        ),
        foreign_keys=lambda: [OrderItem.product_id],
    )


class Conversation(TimestampMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_conversations_organization_id"),
        ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            ["customers.organization_id", "customers.id"],
            name="fk_conversations_customer_same_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "assigned_user_id"],
            [
                "organization_memberships.organization_id",
                "organization_memberships.user_id",
            ],
            name="fk_conversations_assignee_same_organization",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('open', 'in_progress', 'resolved', 'escalated', 'closed')",
            name="ck_conversations_status",
        ),
        Index("ix_conversations_organization_status", "organization_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")

    organization: Mapped[Organization] = relationship(back_populates="conversations")
    customer: Mapped[Customer] = relationship(
        back_populates="conversations",
        primaryjoin=lambda: and_(
            Customer.id == foreign(Conversation.customer_id),
            Customer.organization_id == Conversation.organization_id,
        ),
        foreign_keys=lambda: [Conversation.customer_id],
    )
    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation", cascade="all, delete-orphan"
    )
    tickets: Mapped[list[SupportTicket]] = relationship(
        back_populates="conversation",
        primaryjoin=lambda: and_(
            Conversation.id == foreign(SupportTicket.conversation_id),
            Conversation.organization_id == SupportTicket.organization_id,
        ),
        foreign_keys=lambda: [SupportTicket.conversation_id],
    )
    assigned_membership: Mapped[OrganizationMembership | None] = relationship(
        back_populates="assigned_conversations",
        primaryjoin=lambda: and_(
            OrganizationMembership.organization_id == Conversation.organization_id,
            OrganizationMembership.user_id == foreign(Conversation.assigned_user_id),
        ),
        foreign_keys=lambda: [Conversation.assigned_user_id],
    )


class Message(TimestampMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "conversation_id"],
            ["conversations.organization_id", "conversations.id"],
            name="fk_messages_conversation_same_organization",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "sender_type IN ('customer', 'assistant', 'support_agent', 'system')",
            name="ck_messages_sender_type",
        ),
        Index("ix_messages_organization_conversation", "organization_id", "conversation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    sender_type: Mapped[str] = mapped_column(String(24), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class SupportTicket(TimestampMixin, Base):
    __tablename__ = "support_tickets"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_support_tickets_organization_id"),
        UniqueConstraint(
            "organization_id", "ticket_number", name="uq_support_tickets_organization_number"
        ),
        ForeignKeyConstraint(
            ["organization_id", "customer_id"],
            ["customers.organization_id", "customers.id"],
            name="fk_support_tickets_customer_same_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "conversation_id"],
            ["conversations.organization_id", "conversations.id"],
            name="fk_support_tickets_conversation_same_organization",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["organization_id", "assigned_user_id"],
            [
                "organization_memberships.organization_id",
                "organization_memberships.user_id",
            ],
            name="fk_support_tickets_assignee_same_organization",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'urgent')",
            name="ck_support_tickets_priority",
        ),
        CheckConstraint(
            "status IN ('open', 'in_progress', 'resolved', 'closed')",
            name="ck_support_tickets_status",
        ),
        Index("ix_support_tickets_organization_status", "organization_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    ticket_number: Mapped[str] = mapped_column(String(40), nullable=False)
    subject: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="normal")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")

    organization: Mapped[Organization] = relationship(back_populates="tickets")
    customer: Mapped[Customer] = relationship(
        back_populates="tickets",
        primaryjoin=lambda: and_(
            Customer.id == foreign(SupportTicket.customer_id),
            Customer.organization_id == SupportTicket.organization_id,
        ),
        foreign_keys=lambda: [SupportTicket.customer_id],
    )
    conversation: Mapped[Conversation | None] = relationship(
        back_populates="tickets",
        primaryjoin=lambda: and_(
            Conversation.id == foreign(SupportTicket.conversation_id),
            Conversation.organization_id == SupportTicket.organization_id,
        ),
        foreign_keys=lambda: [SupportTicket.conversation_id],
    )
    assigned_membership: Mapped[OrganizationMembership | None] = relationship(
        back_populates="assigned_tickets",
        primaryjoin=lambda: and_(
            OrganizationMembership.organization_id == SupportTicket.organization_id,
            OrganizationMembership.user_id == foreign(SupportTicket.assigned_user_id),
        ),
        foreign_keys=lambda: [SupportTicket.assigned_user_id],
    )


class KnowledgeDocument(TimestampMixin, Base):
    __tablename__ = "knowledge_documents"
    __table_args__ = (
        UniqueConstraint("organization_id", "id", name="uq_knowledge_documents_organization_id"),
        CheckConstraint(
            "status IN ('queued', 'processing', 'completed', 'failed')",
            name="ck_knowledge_documents_status",
        ),
        CheckConstraint("file_size_bytes > 0", name="ck_knowledge_documents_file_size_positive"),
        CheckConstraint("chunk_count >= 0", name="ck_knowledge_documents_chunk_count_nonnegative"),
        CheckConstraint(
            "embedding_dimensions IS NULL OR embedding_dimensions = 1536",
            name="ck_knowledge_documents_embedding_dimensions",
        ),
        Index("ix_knowledge_documents_organization_created", "organization_id", "created_at"),
        Index("ix_knowledge_documents_organization_status", "organization_id", "status"),
        Index("ix_knowledge_documents_organization_filename", "organization_id", "filename"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_extension: Mapped[str] = mapped_column(String(16), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(nullable=False)
    sha256_checksum: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    processing_error: Mapped[str | None] = mapped_column(String(500))
    chunk_count: Mapped[int] = mapped_column(nullable=False, default=0, server_default="0")
    embedding_provider: Mapped[str | None] = mapped_column(String(80))
    embedding_model: Mapped[str | None] = mapped_column(String(160))
    embedding_dimensions: Mapped[int | None] = mapped_column()

    organization: Mapped[Organization] = relationship(back_populates="knowledge_documents")
    chunks: Mapped[list[KnowledgeChunk]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        primaryjoin=lambda: and_(
            KnowledgeDocument.id == foreign(KnowledgeChunk.document_id),
            KnowledgeDocument.organization_id == KnowledgeChunk.organization_id,
        ),
        foreign_keys=lambda: [KnowledgeChunk.document_id],
        passive_deletes=True,
    )


class KnowledgeChunk(TimestampMixin, Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "document_id"],
            ["knowledge_documents.organization_id", "knowledge_documents.id"],
            name="fk_knowledge_chunks_document_same_organization",
            ondelete="CASCADE",
        ),
        UniqueConstraint(
            "organization_id",
            "document_id",
            "chunk_index",
            name="uq_knowledge_chunks_document_index",
        ),
        CheckConstraint("chunk_index >= 0", name="ck_knowledge_chunks_index_nonnegative"),
        CheckConstraint(
            "char_start >= 0 AND char_end > char_start",
            name="ck_knowledge_chunks_character_range",
        ),
        CheckConstraint(
            "page_number IS NULL OR page_number > 0",
            name="ck_knowledge_chunks_page_number_positive",
        ),
        Index("ix_knowledge_chunks_organization_document", "organization_id", "document_id"),
        Index(
            "ix_knowledge_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"m": "16", "ef_construction": "64"},
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    chunk_index: Mapped[int] = mapped_column(nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int | None] = mapped_column()
    char_start: Mapped[int] = mapped_column(nullable=False)
    char_end: Mapped[int] = mapped_column(nullable=False)
    chunk_metadata: Mapped[dict[str, object]] = mapped_column(
        "metadata", JSON, nullable=False, default=dict
    )
    embedding: Mapped[list[float]] = mapped_column(Vector(VECTOR_DIMENSIONS), nullable=False)

    document: Mapped[KnowledgeDocument] = relationship(
        back_populates="chunks",
        primaryjoin=lambda: and_(
            KnowledgeDocument.id == foreign(KnowledgeChunk.document_id),
            KnowledgeDocument.organization_id == KnowledgeChunk.organization_id,
        ),
        foreign_keys=lambda: [KnowledgeChunk.document_id],
    )
