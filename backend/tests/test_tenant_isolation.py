from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.db.models import (
    Customer,
    Order,
    Organization,
    OrganizationMembership,
    OrganizationRole,
    Product,
    User,
)

PASSWORD = "correct-horse-battery-staple-42"


def register(client, email: str, name: str) -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": PASSWORD,
            "organization_name": f"{name} Workspace",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def headers(user: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {user['access_token']}"}


def test_customers_orders_and_dashboard_are_organization_scoped(client, db_session: Session):
    alpha = register(client, "alpha@example.com", "Alpha")
    beta = register(client, "beta@example.com", "Beta")
    beta_org_id = beta["current_organization"]["id"]
    alpha_customer = Customer(
        organization_id=UUID(alpha["current_organization"]["id"]),
        full_name="Private Alpha Customer",
        email="alpha-private@example.com",
    )
    foreign_customer = Customer(
        organization_id=UUID(beta_org_id),
        full_name="Private Beta Customer",
        email="private@example.com",
    )
    foreign_product = Product(
        organization_id=UUID(beta_org_id),
        sku="BETA-001",
        name="Private Beta Product",
        description="Not shared with Alpha",
        price=25,
    )
    foreign_order = Order(
        organization_id=UUID(beta_org_id),
        customer=foreign_customer,
        order_number="BETA-1001",
        status="processing",
        total_amount=25,
    )
    db_session.add_all([alpha_customer, foreign_customer, foreign_product, foreign_order])
    db_session.commit()

    alpha_list = client.get("/api/v1/customers", headers=headers(alpha))
    alpha_dashboard = client.get("/api/v1/dashboard/overview", headers=headers(alpha))
    foreign_detail = client.get(f"/api/v1/customers/{foreign_customer.id}", headers=headers(alpha))
    alpha_orders = client.get("/api/v1/orders", headers=headers(alpha))
    foreign_order_detail = client.get(f"/api/v1/orders/{foreign_order.id}", headers=headers(alpha))

    assert alpha_list.status_code == 200
    assert [item["id"] for item in alpha_list.json()] == [str(alpha_customer.id)]
    assert alpha_dashboard.json()["customers"] == 1
    assert (
        client.get(f"/api/v1/customers/{alpha_customer.id}", headers=headers(alpha)).status_code
        == 200
    )
    assert foreign_detail.status_code == 404
    assert alpha_orders.json() == []
    assert foreign_order_detail.status_code == 404


def test_signed_token_cannot_claim_an_unrelated_organization(client, db_session: Session, settings):
    alpha = register(client, "alpha@example.com", "Alpha")
    register(client, "beta@example.com", "Beta")
    alpha_id = alpha["current_organization"]["id"]
    beta_user = db_session.scalar(select(User).where(User.email == "beta@example.com"))
    assert beta_user is not None

    forged_scope, _ = create_access_token(
        user_id=beta_user.id,
        organization_id=UUID(alpha_id),
        auth_version=beta_user.auth_version,
        settings=settings,
    )
    response = client.get(
        "/api/v1/dashboard/overview",
        headers={"Authorization": f"Bearer {forged_scope}"},
    )
    assert response.status_code == 403


def test_tenant_database_constraints_reject_cross_organization_relationships(db_session: Session):
    alpha = Organization(name="Alpha", slug="alpha")
    beta = Organization(name="Beta", slug="beta")
    db_session.add_all([alpha, beta])
    db_session.flush()
    alpha_customer = Customer(
        organization_id=alpha.id,
        full_name="Alpha Customer",
        email="alpha@example.com",
    )
    beta_customer = Customer(
        organization_id=beta.id,
        full_name="Beta Customer",
        email="beta@example.com",
    )
    db_session.add_all([alpha_customer, beta_customer])
    db_session.flush()
    with pytest.raises(IntegrityError):
        with db_session.begin_nested():
            db_session.add(
                Order(
                    organization_id=alpha.id,
                    customer_id=beta_customer.id,
                    order_number="ALPHA-FOREIGN",
                    status="pending",
                    total_amount=1,
                )
            )
            db_session.flush()
    assert db_session.scalar(select(Customer).where(Customer.id == alpha_customer.id)) is not None


def test_support_agent_has_only_the_assigned_workspace_role(client, db_session: Session):
    register(client, "owner@example.com", "Owner")
    agent = register(client, "agent@example.com", "Agent")
    agent_user = db_session.scalar(select(User).where(User.email == "agent@example.com"))
    organization = db_session.scalar(
        select(Organization).where(Organization.slug == "owner-workspace")
    )
    assert agent_user is not None and organization is not None
    db_session.add(
        OrganizationMembership(
            organization_id=organization.id,
            user_id=agent_user.id,
            role=OrganizationRole.SUPPORT_AGENT.value,
        )
    )
    db_session.commit()
    selected = client.post(
        f"/api/v1/organizations/{organization.id}/select",
        headers=headers(agent),
    )
    assert selected.status_code == 200
    assert selected.json()["current_organization"]["role"] == "support_agent"
    assert (
        client.get(
            "/api/v1/organizations/current/members",
            headers=headers(selected.json()),
        ).status_code
        == 403
    )
