from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Customer, Order, OrderItem, Organization, Product


def test_core_relationships_load_within_one_workspace(db_session: Session):
    organization = Organization(name="Northstar", slug="northstar")
    customer = Customer(
        organization=organization,
        full_name="Avery Bennett",
        email="avery@example.com",
    )
    product = Product(
        organization=organization,
        sku="NW-001",
        name="Trail Bottle",
        description="Insulated bottle",
        price=Decimal("36.00"),
    )
    db_session.add_all([organization, customer, product])
    db_session.flush()
    order = Order(
        organization_id=organization.id,
        customer=customer,
        order_number="NS-1001",
        status="processing",
        total_amount=Decimal("72.00"),
    )
    order.items.append(
        OrderItem(
            organization_id=organization.id,
            product=product,
            quantity=2,
            unit_price=Decimal("36.00"),
        )
    )
    db_session.add(order)
    db_session.commit()

    loaded_order = db_session.scalar(select(Order).where(Order.order_number == "NS-1001"))
    assert loaded_order is not None
    assert loaded_order.customer.full_name == "Avery Bennett"
    assert loaded_order.items[0].product.name == "Trail Bottle"
    assert loaded_order in customer.orders
    assert loaded_order.items[0] in product.order_items
