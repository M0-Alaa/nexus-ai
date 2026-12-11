from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import verify_password
from app.db.models import (
    Assistant,
    Conversation,
    Customer,
    Message,
    Order,
    Organization,
    OrganizationMembership,
    SupportTicket,
    User,
)
from scripts.seed_demo import seed_demo


def test_demo_seed_is_realistic_and_idempotent(db_session: Session):
    settings = Settings(
        _env_file=None,
        demo_admin_password=SecretStr("demo-admin-test-password-only"),
        demo_agent_password=SecretStr("demo-agent-test-password-only"),
    )

    first = seed_demo(db_session, settings)
    second = seed_demo(db_session, settings)

    organization = db_session.scalar(
        select(Organization).where(Organization.slug == "northstar-outfitters")
    )
    assert first == second == {"customers": 24, "products": 12, "orders": 36, "conversations": 10}
    assert organization is not None
    assert (
        db_session.scalar(select(Assistant).where(Assistant.organization_id == organization.id))
        is not None
    )
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(SupportTicket)
            .where(SupportTicket.organization_id == organization.id)
        )
        == 2
    )
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(OrganizationMembership)
            .where(OrganizationMembership.organization_id == organization.id)
        )
        == 2
    )
    admin = db_session.scalar(select(User).where(User.email == "admin@northstar-outfitters.demo"))
    assert admin is not None
    assert verify_password("demo-admin-test-password-only", admin.password_hash)
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(Customer)
            .where(Customer.organization_id == organization.id)
        )
        == 24
    )
    assert (
        db_session.scalar(
            select(func.count()).select_from(Order).where(Order.organization_id == organization.id)
        )
        == 36
    )
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.organization_id == organization.id)
        )
        == 10
    )
    assigned_conversation = db_session.scalar(
        select(Conversation)
        .where(
            Conversation.organization_id == organization.id,
            Conversation.assigned_user_id.is_not(None),
        )
        .order_by(Conversation.created_at)
    )
    assert assigned_conversation is not None
    assert len(assigned_conversation.messages) == 2
    assert assigned_conversation.assigned_membership is not None
    assert (
        assigned_conversation.assigned_membership.user.email == "support@northstar-outfitters.demo"
    )
    ticket = db_session.scalar(
        select(SupportTicket).where(SupportTicket.organization_id == organization.id)
    )
    assert ticket is not None
    assert ticket.customer.full_name
    assert ticket.conversation is not None
    assert ticket.assigned_membership is not None
    assert ticket.assigned_membership.user.email == "support@northstar-outfitters.demo"
    assert (
        db_session.scalar(
            select(func.count())
            .select_from(Message)
            .where(Message.organization_id == organization.id)
        )
        == 20
    )
