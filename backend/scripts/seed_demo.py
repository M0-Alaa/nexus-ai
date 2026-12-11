"""Create a repeatable Northstar Outfitters demo workspace and sample records."""

from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import _get_session_factory
from app.core.security import hash_password
from app.db.models import (
    Assistant,
    Conversation,
    Customer,
    Message,
    Order,
    OrderItem,
    Organization,
    OrganizationMembership,
    OrganizationRole,
    Product,
    SupportTicket,
    User,
)

PRODUCTS = [
    ("NW-001", "Everyday Canvas Tote", "A durable recycled-canvas carryall.", "28.00"),
    ("NW-002", "Trail Bottle 750 ml", "Insulated stainless steel bottle.", "36.00"),
    ("NW-003", "Merino Travel Socks", "Lightweight merino-blend socks.", "18.00"),
    ("NW-004", "Commuter Sling", "Weather-resistant crossbody bag.", "64.00"),
    ("NW-005", "Packable Windbreaker", "A breathable layer for changing weather.", "92.00"),
    ("NW-006", "Ridge Fleece Pullover", "Midweight recycled-fleece pullover.", "78.00"),
    ("NW-007", "Field Notes Set", "Three pocket notebooks with recycled paper.", "14.00"),
    ("NW-008", "Alpine Beanie", "Soft merino-blend cold-weather beanie.", "32.00"),
    ("NW-009", "Weekend Duffel 40L", "Carry-on sized duffel with shoe pocket.", "118.00"),
    ("NW-010", "Cedar Camp Mug", "Double-wall enamel mug for camp or home.", "24.00"),
    ("NW-011", "Lightweight Daypack", "A 22-liter everyday and trail pack.", "86.00"),
    ("NW-012", "Merino Base Layer", "A breathable long-sleeve base layer.", "104.00"),
]

CUSTOMERS = [
    ("Avery Bennett", "avery.bennett@example.com"),
    ("Jordan Kim", "jordan.kim@example.com"),
    ("Morgan Patel", "morgan.patel@example.com"),
    ("Riley Thompson", "riley.thompson@example.com"),
    ("Casey Rivera", "casey.rivera@example.com"),
    ("Taylor Brooks", "taylor.brooks@example.com"),
    ("Quinn Parker", "quinn.parker@example.com"),
    ("Jamie Nguyen", "jamie.nguyen@example.com"),
    ("Drew Wilson", "drew.wilson@example.com"),
    ("Alex Morgan", "alex.morgan@example.com"),
    ("Sam Carter", "sam.carter@example.com"),
    ("Cameron Davis", "cameron.davis@example.com"),
    ("Reese Foster", "reese.foster@example.com"),
    ("Kendall Price", "kendall.price@example.com"),
    ("Skyler Hayes", "skyler.hayes@example.com"),
    ("Robin Ellis", "robin.ellis@example.com"),
    ("Peyton Ward", "peyton.ward@example.com"),
    ("Emerson Lee", "emerson.lee@example.com"),
    ("Finley Clark", "finley.clark@example.com"),
    ("Harper Lewis", "harper.lewis@example.com"),
    ("Sage Mitchell", "sage.mitchell@example.com"),
    ("Dakota Young", "dakota.young@example.com"),
    ("Rowan Scott", "rowan.scott@example.com"),
    ("Blake Adams", "blake.adams@example.com"),
]

STATUSES = ("delivered", "delivered", "shipped", "processing", "pending", "cancelled")
CONVERSATION_EXAMPLES = (
    ("Where is my order?", "Your order has shipped and is expected within two business days."),
    ("Can I exchange a jacket?", "We can help with an exchange within 30 days of delivery."),
    ("Is this bottle dishwasher safe?", "We recommend hand washing to protect the finish."),
    (
        "Update my delivery address",
        "I can check whether the order is still eligible for an address change.",
    ),
    ("Do you ship internationally?", "We currently ship to the US and Canada."),
    ("The zipper is stuck", "I’m sorry about that. I’ll connect you with our support team."),
    ("What size should I choose?", "Our size guide includes garment measurements for each fit."),
    ("I was charged twice", "I’ll flag this for a billing specialist to review."),
    ("Can I change my order?", "Orders can be changed before they enter fulfillment."),
    (
        "How do I return a gift?",
        "A gift can be returned with the order number from the packing slip.",
    ),
)


def _get_or_create_user(
    db: Session,
    email: str,
    full_name: str,
    password: str,
) -> User:
    user = db.scalar(select(User).where(User.email == email.lower()))
    if user is None:
        user = User(
            email=email.lower(),
            full_name=full_name,
            password_hash=hash_password(password),
        )
        db.add(user)
        db.flush()
    return user


def seed_demo(db: Session, settings: Settings) -> dict[str, int]:
    """Seed demo fixtures; credentials are required from environment settings."""
    if not settings.demo_admin_password or not settings.demo_agent_password:
        raise RuntimeError("DEMO_ADMIN_PASSWORD and DEMO_AGENT_PASSWORD must be configured")

    organization = db.scalar(
        select(Organization).where(Organization.slug == "northstar-outfitters")
    )
    if organization is None:
        organization = Organization(
            name="Northstar Outfitters",
            slug="northstar-outfitters",
        )
        db.add(organization)
        db.flush()

    admin = _get_or_create_user(
        db,
        settings.demo_admin_email,
        "Olivia Chen",
        settings.demo_admin_password.get_secret_value(),
    )
    agent = _get_or_create_user(
        db,
        settings.demo_agent_email,
        "Noah Williams",
        settings.demo_agent_password.get_secret_value(),
    )
    for user, role in (
        (admin, OrganizationRole.BUSINESS_ADMIN.value),
        (agent, OrganizationRole.SUPPORT_AGENT.value),
    ):
        membership = db.get(OrganizationMembership, (organization.id, user.id))
        if membership is None:
            db.add(
                OrganizationMembership(
                    organization_id=organization.id,
                    user_id=user.id,
                    role=role,
                    is_active=True,
                )
            )

    assistant = db.scalar(select(Assistant).where(Assistant.organization_id == organization.id))
    if assistant is None:
        db.add(
            Assistant(
                organization_id=organization.id,
                name="Northstar Assistant",
                business_name=organization.name,
                tone="warm and practical",
                language="en",
                welcome_message="Welcome to Northstar Outfitters. What can we help with?",
                business_rules=(
                    "Returns are accepted within 30 days of delivery. "
                    "Never promise an order change until fulfillment status is confirmed."
                ),
            )
        )

    db.flush()
    products = list(
        db.scalars(
            select(Product).where(Product.organization_id == organization.id).order_by(Product.sku)
        ).all()
    )
    if not products:
        products = [
            Product(
                organization_id=organization.id,
                sku=sku,
                name=name,
                description=description,
                price=Decimal(price),
            )
            for sku, name, description, price in PRODUCTS
        ]
        db.add_all(products)

    customers = list(
        db.scalars(
            select(Customer)
            .where(Customer.organization_id == organization.id)
            .order_by(Customer.email)
        ).all()
    )
    if not customers:
        customers = [
            Customer(organization_id=organization.id, full_name=name, email=email)
            for name, email in CUSTOMERS
        ]
        db.add_all(customers)

    db.flush()
    if (
        db.scalar(
            select(func.count()).select_from(Order).where(Order.organization_id == organization.id)
        )
        == 0
    ):
        orders = []
        for index in range(36):
            customer = customers[index % len(customers)]
            product = products[index % len(products)]
            quantity = 1 + (index % 3 == 0)
            order = Order(
                organization_id=organization.id,
                customer=customer,
                order_number=f"NS-{2026001 + index}",
                status=STATUSES[index % len(STATUSES)],
                total_amount=product.price * quantity,
                currency="USD",
            )
            order.items.append(
                OrderItem(
                    organization_id=organization.id,
                    product=product,
                    quantity=quantity,
                    unit_price=product.price,
                )
            )
            orders.append(order)
        db.add_all(orders)

    if (
        db.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.organization_id == organization.id)
        )
        == 0
    ):
        conversations = []
        for index, (question, answer) in enumerate(CONVERSATION_EXAMPLES):
            conversation = Conversation(
                organization_id=organization.id,
                customer=customers[(index * 2) % len(customers)],
                assigned_user_id=agent.id if index in (5, 7) else None,
                subject=question,
                status=("resolved", "open", "in_progress", "escalated", "closed")[index % 5],
            )
            conversation.messages.extend(
                [
                    Message(
                        organization_id=organization.id,
                        sender_type="customer",
                        body=question,
                    ),
                    Message(
                        organization_id=organization.id,
                        sender_type="assistant",
                        body=answer,
                    ),
                ]
            )
            conversations.append(conversation)
        db.add_all(conversations)
        db.flush()
        for index, conversation in enumerate(conversations):
            if index in (5, 7):
                db.add(
                    SupportTicket(
                        organization_id=organization.id,
                        customer_id=conversation.customer_id,
                        conversation=conversation,
                        assigned_user_id=agent.id,
                        ticket_number=f"NST-{2026001 + index}",
                        subject=conversation.subject,
                        description=(
                            "A support teammate needs to review this conversation and follow up."
                        ),
                        priority="high" if index == 7 else "normal",
                        status="open" if index == 7 else "in_progress",
                    )
                )

    db.commit()
    return {
        "customers": int(
            db.scalar(
                select(func.count())
                .select_from(Customer)
                .where(Customer.organization_id == organization.id)
            )
            or 0
        ),
        "products": int(
            db.scalar(
                select(func.count())
                .select_from(Product)
                .where(Product.organization_id == organization.id)
            )
            or 0
        ),
        "orders": int(
            db.scalar(
                select(func.count())
                .select_from(Order)
                .where(Order.organization_id == organization.id)
            )
            or 0
        ),
        "conversations": int(
            db.scalar(
                select(func.count())
                .select_from(Conversation)
                .where(Conversation.organization_id == organization.id)
            )
            or 0
        ),
    }


def main() -> None:
    settings = get_settings()
    with _get_session_factory()() as db:
        counts = seed_demo(db, settings)
    summary = ", ".join(f"{key}={value}" for key, value in counts.items())
    print("Demo workspace seed completed:", summary)


if __name__ == "__main__":
    main()
