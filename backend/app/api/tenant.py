from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.dependencies import CurrentMembership
from app.core.database import get_db
from app.db.models import (
    Conversation,
    Customer,
    Order,
    SupportTicket,
)
from app.schemas import CustomerRead, DashboardOverview, OrderRead

router = APIRouter(prefix="/api/v1", tags=["workspace data"])


def _count_for_organization(
    db: Session,
    model: type,
    organization_id: UUID,
    *conditions: object,
) -> int:
    statement = (
        select(func.count())
        .select_from(model)
        .where(
            model.organization_id == organization_id,
            *conditions,
        )
    )
    return int(db.scalar(statement) or 0)


@router.get("/dashboard/overview", response_model=DashboardOverview)
def dashboard_overview(
    membership: CurrentMembership,
    db: Annotated[Session, Depends(get_db)],
) -> DashboardOverview:
    organization_id = membership.organization_id
    return DashboardOverview(
        customers=_count_for_organization(db, Customer, organization_id),
        orders=_count_for_organization(db, Order, organization_id),
        conversations=_count_for_organization(db, Conversation, organization_id),
        active_conversations=_count_for_organization(
            db,
            Conversation,
            organization_id,
            Conversation.status.in_(("open", "in_progress")),
        ),
        resolved_conversations=_count_for_organization(
            db, Conversation, organization_id, Conversation.status == "resolved"
        ),
        escalated_conversations=_count_for_organization(
            db, Conversation, organization_id, Conversation.status == "escalated"
        ),
        open_tickets=_count_for_organization(
            db,
            SupportTicket,
            organization_id,
            SupportTicket.status.in_(("open", "in_progress")),
        ),
    )


@router.get("/customers", response_model=list[CustomerRead])
def list_customers(
    membership: CurrentMembership,
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[CustomerRead]:
    statement = select(Customer).where(Customer.organization_id == membership.organization_id)
    if search:
        term = f"%{search.strip()}%"
        statement = statement.where(Customer.full_name.ilike(term) | Customer.email.ilike(term))
    customers = db.scalars(
        statement.order_by(Customer.full_name, Customer.id).limit(limit).offset(offset)
    ).all()
    return [CustomerRead.model_validate(customer) for customer in customers]


@router.get("/customers/{customer_id}", response_model=CustomerRead)
def get_customer(
    customer_id: UUID,
    membership: CurrentMembership,
    db: Annotated[Session, Depends(get_db)],
) -> CustomerRead:
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.organization_id == membership.organization_id,
        )
    )
    if customer is None:
        raise HTTPException(status_code=404, detail="Customer not found")
    return CustomerRead.model_validate(customer)


@router.get("/orders", response_model=list[OrderRead])
def list_orders(
    membership: CurrentMembership,
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[OrderRead]:
    orders = db.scalars(
        select(Order)
        .options(joinedload(Order.customer))
        .where(Order.organization_id == membership.organization_id)
        .order_by(Order.created_at.desc(), Order.id)
        .limit(limit)
        .offset(offset)
    ).all()
    return [
        OrderRead(
            id=order.id,
            order_number=order.order_number,
            customer_name=order.customer.full_name,
            status=order.status,
            total_amount=order.total_amount,
            currency=order.currency,
            created_at=order.created_at,
        )
        for order in orders
    ]


@router.get("/orders/{order_id}", response_model=OrderRead)
def get_order(
    order_id: UUID,
    membership: CurrentMembership,
    db: Annotated[Session, Depends(get_db)],
) -> OrderRead:
    order = db.scalar(
        select(Order)
        .options(joinedload(Order.customer))
        .where(
            Order.id == order_id,
            Order.organization_id == membership.organization_id,
        )
    )
    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")
    return OrderRead(
        id=order.id,
        order_number=order.order_number,
        customer_name=order.customer.full_name,
        status=order.status,
        total_amount=order.total_amount,
        currency=order.currency,
        created_at=order.created_at,
    )
