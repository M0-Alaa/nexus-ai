from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import verify_password
from app.db.models import Assistant, OrganizationMembership, OrganizationRole, User


def register(client, email: str, organization_name: str = "Northstar Outfitters") -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Olivia Chen",
            "email": email,
            "password": "correct-horse-battery-staple-42",
            "organization_name": organization_name,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def auth_header(response: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {response['access_token']}"}


def test_registration_hashes_password_and_creates_admin_workspace(client, db_session: Session):
    result = register(client, "Olivia@Example.com")

    user = db_session.scalar(select(User).where(User.email == "olivia@example.com"))
    assert user is not None
    assert user.password_hash != "correct-horse-battery-staple-42"
    assert verify_password("correct-horse-battery-staple-42", user.password_hash)
    membership = db_session.get(
        OrganizationMembership,
        (UUID(result["current_organization"]["id"]), user.id),
    )
    assert membership is not None
    assert membership.role == OrganizationRole.BUSINESS_ADMIN.value
    assistant = db_session.scalar(
        select(Assistant).where(Assistant.organization_id == membership.organization_id)
    )
    assert assistant is not None
    assert "password" not in result["user"]
    assert client.get("/api/v1/auth/me", headers=auth_header(result)).status_code == 200


def test_registration_rejects_duplicate_email_and_weak_password(client):
    register(client, "olivia@example.com")

    duplicate = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Other Person",
            "email": "OLIVIA@example.com",
            "password": "another-secure-password-42",
            "organization_name": "Other Workspace",
        },
    )
    weak = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Other Person",
            "email": "other@example.com",
            "password": "too-short",
            "organization_name": "Other Workspace",
        },
    )
    assert duplicate.status_code == 409
    assert weak.status_code == 422


def test_password_verification_fails_closed_for_malformed_hash():
    assert not verify_password("some-password", "not-a-password-hash")


def test_login_and_invalid_credentials(client):
    register(client, "olivia@example.com")

    valid = client.post(
        "/api/v1/auth/login",
        json={"email": "OLIVIA@example.com", "password": "correct-horse-battery-staple-42"},
    )
    wrong_password = client.post(
        "/api/v1/auth/login",
        json={"email": "olivia@example.com", "password": "incorrect-password-value"},
    )
    unknown_user = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "incorrect-password-value"},
    )

    assert valid.status_code == 200
    assert valid.json()["token_type"] == "bearer"
    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()


def test_protected_routes_require_valid_token_and_logout_revokes_tokens(client):
    assert client.get("/api/v1/dashboard/overview").status_code == 401
    registered = register(client, "olivia@example.com")
    headers = auth_header(registered)
    assert client.get("/api/v1/dashboard/overview", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/v1/dashboard/overview", headers=headers).status_code == 401


def test_membership_and_workspace_switch_requires_membership(client):
    owner = register(client, "owner@example.com", "Northstar")
    stranger = register(client, "stranger@example.com", "Contoso")
    owner_org_id = owner["current_organization"]["id"]

    allowed = client.post(
        f"/api/v1/organizations/{owner_org_id}/select",
        headers=auth_header(owner),
    )
    denied = client.post(
        f"/api/v1/organizations/{owner_org_id}/select",
        headers=auth_header(stranger),
    )
    memberships = client.get("/api/v1/organizations", headers=auth_header(stranger))

    assert allowed.status_code == 200
    assert denied.status_code == 404
    assert len(memberships.json()) == 1
    assert memberships.json()[0]["id"] == stranger["current_organization"]["id"]


def test_business_admin_can_create_workspace_and_manage_members(client):
    owner = register(client, "owner@example.com", "Northstar")
    teammate = register(client, "agent@example.com", "Agent Home")
    admin_headers = auth_header(owner)

    added = client.post(
        "/api/v1/organizations/current/members",
        headers=admin_headers,
        json={"email": "agent@example.com", "role": "support_agent"},
    )
    selected = client.post(
        f"/api/v1/organizations/{owner['current_organization']['id']}/select",
        headers=auth_header(teammate),
    )
    agent_headers = auth_header(selected.json())
    denied = client.get("/api/v1/organizations/current/members", headers=agent_headers)
    created_workspace = client.post(
        "/api/v1/organizations",
        headers=admin_headers,
        json={"name": "Northstar Returns"},
    )

    assert added.status_code == 201
    assert added.json()["role"] == "support_agent"
    assert selected.status_code == 200
    assert denied.status_code == 403
    assert created_workspace.status_code == 201
    assert created_workspace.json()["current_organization"]["name"] == "Northstar Returns"

    removed = client.delete(
        f"/api/v1/organizations/current/members/{teammate['user']['id']}",
        headers=admin_headers,
    )
    inactive_token = client.get("/api/v1/auth/me", headers=agent_headers)
    reactivated = client.post(
        "/api/v1/organizations/current/members",
        headers=admin_headers,
        json={"email": "agent@example.com", "role": "support_agent"},
    )
    assert removed.status_code == 204
    assert inactive_token.status_code == 403
    assert reactivated.status_code == 201


def test_business_admin_prevents_removal_of_last_admin(client):
    owner = register(client, "owner@example.com")
    owner_id = owner["user"]["id"]

    demote = client.patch(
        f"/api/v1/organizations/current/members/{owner_id}",
        headers=auth_header(owner),
        json={"role": "support_agent"},
    )
    remove = client.delete(
        f"/api/v1/organizations/current/members/{owner_id}",
        headers=auth_header(owner),
    )

    assert demote.status_code == 409
    assert remove.status_code == 409
