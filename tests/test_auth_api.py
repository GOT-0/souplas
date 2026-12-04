import io
import json
import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import select, update

from conftest import AuthDatabase
from souplas.api.dependencies import get_auth_service
from souplas.api.routes import auth as auth_routes
from souplas.domains.auth.security import decrypt, hash_password
from souplas.domains.auth.service import AuthService
from souplas.main import create_app
from souplas.models.auth import AuthEvent
from souplas.models.identity import User, UserProfile, UserStatus
from souplas.models.newsletter import NewsletterDelivery, NewsletterSubscriberEvent

PASSWORD = "Example password for API tests 1234"


@pytest.fixture
async def client(
    auth_db: AuthDatabase, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncClient]:
    application = create_app()

    async def service_override() -> AsyncIterator[AuthService]:
        async with auth_db.service() as service:
            yield service

    async def no_external_delivery() -> None:
        pass

    application.dependency_overrides[get_auth_service] = service_override
    monkeypatch.setattr(auth_routes, "send_pending_mail", no_external_delivery)
    async with AsyncClient(
        transport=ASGITransport(app=application), base_url="http://test"
    ) as client:
        yield client


async def signup(client: AsyncClient, auth_db: AuthDatabase) -> str:
    email = f"api-{uuid.uuid4()}@example.org"
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": PASSWORD,
            "display_name": "API reader",
        },
    )
    assert response.status_code == 202
    token = await auth_db.latest_token()
    response = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert response.status_code == 204
    return email


async def test_http_new_reader_can_login_before_optional_email_verification(
    client: AsyncClient,
) -> None:
    email = f"new-reader-{uuid.uuid4()}@example.org"
    registered = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "display_name": "New Reader",
            "password": PASSWORD,
            "confirm_password": PASSWORD,
        },
    )
    assert registered.status_code == 202
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200 and not login.json()["mfa_required"]
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert not me["email_verified"]
    assert "publications.write" not in me["permissions"]
    assert (await client.get("/api/v1/identity/users", headers=headers)).status_code == 403
    assert (
        await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": PASSWORD, "mfa_code": "123456"},
        )
    ).status_code == 422


async def test_http_registration_login_me_refresh_logout(
    client: AsyncClient, auth_db: AuthDatabase
) -> None:
    email = await signup(client, auth_db)
    response = await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    pair = response.json()
    headers = {"Authorization": "Bearer " + pair["access_token"]}
    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == email
    assert "password_hash" not in me.json()
    assert (await client.get("/api/v1/identity/roles", headers=headers)).status_code == 403
    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": pair["refresh_token"]}
    )
    assert refreshed.status_code == 200
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    headers = {"Authorization": "Bearer " + refreshed.json()["access_token"]}
    assert (await client.post("/api/v1/auth/logout", headers=headers)).status_code == 204
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401


async def test_account_profile_preferences_and_avatar_persist(
    client: AsyncClient, auth_db: AuthDatabase
) -> None:
    email = await signup(client, auth_db)
    pair = (
        await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    ).json()
    headers = {"Authorization": "Bearer " + pair["access_token"]}
    me = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert me["created_at"] and me["preferred_language"] == "fr"
    assert me["notification_email_enabled"] and me["avatar_url"] is None
    assert (
        await client.patch(
            "/api/v1/auth/me", headers=headers, json={"display_name": "  Marie Lectrice  "}
        )
    ).status_code == 204
    assert (
        await client.patch(
            "/api/v1/auth/preferences",
            headers=headers,
            json={"preferred_language": "ht", "notification_email_enabled": False},
        )
    ).status_code == 204
    changed = (await client.get("/api/v1/auth/me", headers=headers)).json()
    assert changed["display_name"] == "Marie Lectrice"
    assert changed["preferred_language"] == "ht" and not changed["notification_email_enabled"]
    assert (
        await client.patch(
            "/api/v1/auth/preferences",
            headers=headers,
            json={"preferred_language": "xx", "notification_email_enabled": True},
        )
    ).status_code == 422

    output = io.BytesIO()
    Image.new("RGB", (900, 600), "red").save(output, format="PNG")
    uploaded = await client.post(
        "/api/v1/auth/avatar",
        headers=headers,
        files={"file": ("avatar.png", output.getvalue(), "image/png")},
    )
    assert uploaded.status_code == 201
    avatar_url = uploaded.json()["avatar_url"]
    image = await client.get(avatar_url)
    assert image.status_code == 200 and image.headers["content-type"] == "image/webp"
    with Image.open(io.BytesIO(image.content)) as decoded:
        assert decoded.width <= 512 and decoded.height <= 512
    assert (await client.get("/api/v1/auth/me", headers=headers)).json()["avatar_url"] == avatar_url
    invalid = await client.post(
        "/api/v1/auth/avatar",
        headers=headers,
        files={"file": ("bad.png", b"not an image", "image/png")},
    )
    assert invalid.status_code == 422
    assert (await client.get(avatar_url)).status_code == 200
    assert {"auth.profile_updated", "auth.preferences_updated", "auth.avatar_updated"}.issubset(
        set(await auth_db.connection.scalars(select(AuthEvent.action)))
    )


async def test_account_password_and_verified_email_change(
    client: AsyncClient, auth_db: AuthDatabase
) -> None:
    email = await signup(client, auth_db)
    first = (
        await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    ).json()
    second = (
        await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    ).json()
    headers = {"Authorization": "Bearer " + first["access_token"]}
    new_password = "A new sufficiently long password 1234"
    bad = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={
            "current_password": "incorrect-secret-123",
            "password": new_password,
            "confirm_password": new_password,
        },
    )
    assert bad.status_code == 400 and "incorrect-secret-123" not in bad.text
    changed = await client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={
            "current_password": PASSWORD,
            "password": new_password,
            "confirm_password": new_password,
        },
    )
    assert changed.status_code == 204
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 200
    assert (
        await client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer " + second["access_token"]}
        )
    ).status_code == 401
    assert (
        await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    ).status_code == 401
    assert (
        await client.post("/api/v1/auth/login", json={"email": email, "password": new_password})
    ).status_code == 200

    new_email = f"changed-{uuid.uuid4()}@example.org"
    requested = await client.post(
        "/api/v1/auth/change-email",
        headers=headers,
        json={"email": new_email, "current_password": new_password},
    )
    assert requested.status_code == 202
    assert (await client.get("/api/v1/auth/me", headers=headers)).json()["email"] == email
    token = await auth_db.latest_token()
    assert (
        await client.post("/api/v1/auth/confirm-email-change", json={"token": token})
    ).status_code == 204
    assert (
        await client.post("/api/v1/auth/confirm-email-change", json={"token": token})
    ).status_code == 400
    assert (await client.get("/api/v1/auth/me", headers=headers)).status_code == 401
    assert (
        await client.post("/api/v1/auth/login", json={"email": email, "password": new_password})
    ).status_code == 401
    assert (
        await client.post("/api/v1/auth/login", json={"email": new_email, "password": new_password})
    ).status_code == 200
    assert {"auth.password_changed", "auth.email_change_requested", "auth.email_changed"}.issubset(
        set(await auth_db.connection.scalars(select(AuthEvent.action)))
    )


async def test_account_newsletter_and_deletion_request(
    client: AsyncClient, auth_db: AuthDatabase
) -> None:
    email = await signup(client, auth_db)
    pair = (
        await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    ).json()
    headers = {"Authorization": "Bearer " + pair["access_token"]}
    assert (await client.get("/api/v1/newsletter/account", headers=headers)).json()[
        "status"
    ] is None
    assert (await client.post("/api/v1/newsletter/account", headers=headers)).status_code == 202
    assert (await client.get("/api/v1/newsletter/account", headers=headers)).json()[
        "status"
    ] == "pending"
    payload = await auth_db.connection.scalar(
        select(NewsletterDelivery.payload_ciphertext)
        .where(NewsletterDelivery.kind == "confirmation")
        .order_by(NewsletterDelivery.created_at.desc())
        .limit(1)
    )
    assert payload
    token = json.loads(decrypt(auth_db.settings, payload))["body"].split("#", 1)[1].strip()
    assert (
        await client.post("/api/v1/newsletter/confirm", json={"token": token})
    ).status_code == 200
    assert (await client.get("/api/v1/newsletter/account", headers=headers)).json()[
        "status"
    ] == "active"
    assert (await client.delete("/api/v1/newsletter/account", headers=headers)).status_code == 204
    assert (await client.get("/api/v1/newsletter/account", headers=headers)).json()[
        "status"
    ] == "unsubscribed"
    assert "subscription.unsubscribed" in set(
        await auth_db.connection.scalars(select(NewsletterSubscriberEvent.action))
    )

    assert (
        await client.post(
            "/api/v1/auth/deletion-request",
            headers=headers,
            json={"current_password": "wrong", "confirmation": "SUPPRIMER"},
        )
    ).status_code == 400
    assert (
        await client.post(
            "/api/v1/auth/deletion-request",
            headers=headers,
            json={"current_password": PASSWORD, "confirmation": "wrong"},
        )
    ).status_code == 422
    assert (
        await client.post(
            "/api/v1/auth/deletion-request",
            headers=headers,
            json={"current_password": PASSWORD, "confirmation": "SUPPRIMER"},
        )
    ).status_code == 204
    assert (await client.get("/api/v1/auth/me", headers=headers)).json()["deletion_requested_at"]
    assert (
        await client.post(
            "/api/v1/auth/deletion-request",
            headers=headers,
            json={"current_password": PASSWORD, "confirmation": "SUPPRIMER"},
        )
    ).status_code == 204
    assert list(
        await auth_db.connection.scalars(
            select(AuthEvent.action).where(AuthEvent.action == "auth.deletion_requested")
        )
    ) == ["auth.deletion_requested"]


async def test_account_updates_require_profile_permission(
    client: AsyncClient, auth_db: AuthDatabase
) -> None:
    user_id = uuid.uuid4()
    await auth_db.connection.execute(
        User.__table__.insert().values(
            id=user_id,
            email=f"no-role-{user_id}@example.org",
            password_hash=await hash_password(PASSWORD),
            status=UserStatus.ACTIVE,
        )
    )
    await auth_db.connection.execute(
        UserProfile.__table__.insert().values(
            user_id=user_id,
            display_name="No role",
        )
    )
    pair = (
        await client.post(
            "/api/v1/auth/login",
            json={"email": f"no-role-{user_id}@example.org", "password": PASSWORD},
        )
    ).json()
    headers = {"Authorization": "Bearer " + pair["access_token"]}
    assert (
        await client.patch("/api/v1/auth/me", headers=headers, json={"display_name": "Denied"})
    ).status_code == 403
    assert (await client.post("/api/v1/newsletter/account", headers=headers)).status_code == 403
    assert (
        await client.post(
            "/api/v1/auth/deletion-request",
            headers=headers,
            json={"current_password": PASSWORD, "confirmation": "SUPPRIMER"},
        )
    ).status_code == 403
    assert (
        await auth_db.connection.scalar(
            select(UserProfile.display_name).where(UserProfile.user_id == user_id)
        )
    ) == "No role"


async def test_http_duplicates_unknown_email_and_bad_credentials_are_generic(
    client: AsyncClient,
) -> None:
    data = {
        "email": f"api-{uuid.uuid4()}@example.org",
        "password": PASSWORD,
        "display_name": "Example",
    }
    first = await client.post("/api/v1/auth/register", json=data)
    second = await client.post("/api/v1/auth/register", json=data)
    assert first.status_code == second.status_code == 202
    assert first.json() == second.json()
    forgotten = await client.post(
        "/api/v1/auth/forgot-password", json={"email": "missing@example.org"}
    )
    assert forgotten.status_code == 202 and forgotten.json() == first.json()
    registered_login = await client.post(
        "/api/v1/auth/login", json={"email": data["email"], "password": PASSWORD}
    )
    missing = await client.post(
        "/api/v1/auth/login", json={"email": "missing@example.org", "password": PASSWORD}
    )
    assert registered_login.status_code == 200
    assert missing.status_code == 401


async def test_http_validation_never_echoes_password_and_rejects_privilege_fields(
    client: AsyncClient,
) -> None:
    secret = "short-secret"
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "example@example.org",
            "password": secret,
            "display_name": "Example",
            "role": "admin",
        },
    )
    assert response.status_code == 422
    assert secret not in response.text
    assert all("input" not in error and "ctx" not in error for error in response.json()["detail"])
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "example@example.org",
            "password": "short",
            "display_name": "Example",
        },
    )
    assert response.status_code == 422 and "short" not in response.text


async def test_reader_password_confirmation_and_mail_status(
    client: AsyncClient,
) -> None:
    email = f"reader-{uuid.uuid4()}@example.org"
    data = {
        "email": email,
        "display_name": "Full reader name",
        "password": PASSWORD,
        "confirm_password": "different-password-1234",
        "return_to": "/fr/articles/un-article",
    }
    mismatch = await client.post("/api/v1/auth/register", json=data)
    assert mismatch.status_code == 422
    assert PASSWORD not in mismatch.text
    assert data["confirm_password"] not in mismatch.text
    assert "Les mots de passe ne correspondent pas" in mismatch.text
    data["confirm_password"] = PASSWORD
    registered = await client.post("/api/v1/auth/register", json=data)
    assert registered.status_code == 202
    assert registered.json()["email_configured"] is False
    forgotten = await client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert forgotten.status_code == 202
    assert forgotten.json()["email_configured"] is False


async def test_http_user_header_cannot_impersonate_and_no_public_bootstrap(
    client: AsyncClient,
) -> None:
    response = await client.get("/api/v1/identity/roles", headers={"X-User-ID": str(uuid.uuid4())})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert (await client.post("/api/v1/auth/create-admin", json={})).status_code == 404


async def test_http_admin_password_login_and_protected_role_changes(
    client: AsyncClient, auth_db: AuthDatabase
) -> None:
    admin_email = f"admin-{uuid.uuid4()}@example.org"
    async with auth_db.service() as service:
        await service.bootstrap_admin(admin_email, PASSWORD, "Operator")
    login = await client.post(
        "/api/v1/auth/login", json={"email": admin_email, "password": PASSWORD}
    )
    assert login.status_code == 200 and not login.json()["mfa_required"]
    headers = {"Authorization": "Bearer " + login.json()["access_token"]}
    assert (await client.get("/api/v1/identity/roles", headers=headers)).status_code == 200
    assert (await client.get("/api/v1/identity/permissions", headers=headers)).status_code == 200
    reader_email = await signup(client, auth_db)
    reader = await client.post(
        "/api/v1/auth/login", json={"email": reader_email, "password": PASSWORD}
    )
    reader_headers = {"Authorization": "Bearer " + reader.json()["access_token"]}
    user = await client.get("/api/v1/auth/me", headers=reader_headers)
    user_id = user.json()["id"]
    assert (await client.get("/api/v1/identity/users", headers=reader_headers)).status_code == 403
    directory = await client.get(
        "/api/v1/identity/users", headers=headers, params={"query": reader_email}
    )
    assert directory.status_code == 200
    assert [(item["id"], item["roles"]) for item in directory.json()] == [(user_id, ["reader"])]
    literal_search = await client.get(
        "/api/v1/identity/users", headers=headers, params={"query": "%"}
    )
    assert literal_search.json() == []
    denied = await client.post(
        f"/api/v1/identity/users/{user_id}/roles",
        headers=reader_headers,
        json={"role_code": "admin"},
    )
    assert denied.status_code == 403
    assigned = await client.post(
        f"/api/v1/identity/users/{user_id}/roles", headers=headers, json={"role_code": "reporter"}
    )
    assert assigned.status_code == 201 and assigned.json()["assigned_by"] is not None
    directory_after = await client.get(
        "/api/v1/identity/users", headers=headers, params={"query": reader_email}
    )
    assert directory_after.json()[0]["roles"] == ["reader", "reporter"]
    promoted = (await client.get("/api/v1/auth/me", headers=reader_headers)).json()
    assert not promoted["mfa_required"] and "reporting.propose" in promoted["permissions"]
    revoked = await client.post(
        f"/api/v1/identity/users/{user_id}/roles/revoke",
        headers=headers,
        json={"role_code": "reporter"},
    )
    assert revoked.status_code == 200 and revoked.json()["revoked_at"] is not None


async def test_admin_can_activate_existing_pending_account_without_email_verification(
    client: AsyncClient, auth_db: AuthDatabase
) -> None:
    email = f"pending-{uuid.uuid4()}@example.org"
    admin_email = f"admin-{uuid.uuid4()}@example.org"
    async with auth_db.service() as service:
        await service.bootstrap_admin(admin_email, PASSWORD, "Operator")
    registered = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": PASSWORD, "display_name": "Pending reader"},
    )
    assert registered.status_code == 202
    await auth_db.connection.execute(
        update(User).where(User.email == email).values(status="pending")
    )
    pending_login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert pending_login.status_code == 401

    admin_login = await client.post(
        "/api/v1/auth/login", json={"email": admin_email, "password": PASSWORD}
    )
    headers = {"Authorization": "Bearer " + admin_login.json()["access_token"]}
    admin_id = (await client.get("/api/v1/auth/me", headers=headers)).json()["id"]
    directory_before = await client.get("/api/v1/identity/users", headers=headers)
    assert directory_before.status_code == 200
    directory = await client.get("/api/v1/identity/users", headers=headers, params={"query": email})
    target = directory.json()[0]
    assert target["status"] == "pending" and not target["email_verified"]
    assert not target["admin_approved"]

    anonymous = await client.post(f"/api/v1/identity/users/{target['id']}/activate")
    assert anonymous.status_code == 401
    approval = await client.post(f"/api/v1/identity/users/{target['id']}/activate", headers=headers)
    assert approval.status_code == 204
    assert (
        await client.post(f"/api/v1/identity/users/{target['id']}/activate", headers=headers)
    ).status_code == 409
    approved = (
        await client.get("/api/v1/identity/users", headers=headers, params={"query": email})
    ).json()[0]
    assert approved["status"] == "active" and approved["admin_approved"]
    assert not approved["email_verified"]

    reader_login = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert reader_login.status_code == 200
    reader_headers = {"Authorization": "Bearer " + reader_login.json()["access_token"]}
    me = await client.get("/api/v1/auth/me", headers=reader_headers)
    assert me.status_code == 200 and not me.json()["email_verified"]
    assert (
        await client.post(f"/api/v1/identity/users/{target['id']}/activate", headers=reader_headers)
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": reader_login.json()["refresh_token"]},
        )
    ).status_code == 200

    audit = await client.get("/api/v1/audit/events?domain=auth&limit=100", headers=headers)
    assert audit.status_code == 200
    approved_event = next(item for item in audit.json() if item["action"] == "auth.user_approved")
    assert approved_event["entity_id"] == target["id"]
    assert approved_event["actor_id"] == admin_id

    async with auth_db.service() as service:
        async with service.session.begin():
            user = await service.session.get(User, uuid.UUID(target["id"]))
            assert user is not None and user.email_verified_at is None
            assert user.admin_approved_at is not None
            event = await service.session.scalar(
                select(AuthEvent).where(
                    AuthEvent.action == "auth.user_approved",
                    AuthEvent.user_id == uuid.UUID(admin_id),
                )
            )
            assert event is not None and event.details["target_user_id"] == target["id"]

    resent = await client.post("/api/v1/auth/resend-verification", json={"email": email})
    assert resent.status_code == 202
    token = await auth_db.latest_token()
    verified = await client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verified.status_code == 204
    after_verification = (
        await client.get("/api/v1/identity/users", headers=headers, params={"query": email})
    ).json()[0]
    assert after_verification["email_verified"] and after_verification["admin_approved"]


async def test_http_password_reset_invalidates_session(
    client: AsyncClient, auth_db: AuthDatabase
) -> None:
    email = await signup(client, auth_db)
    pair = (
        await client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
    ).json()
    await client.post("/api/v1/auth/forgot-password", json={"email": email})
    token = await auth_db.latest_token()
    response = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "password": "New example password 1234"},
    )
    assert response.status_code == 204
    assert (
        await client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer " + pair["access_token"]}
        )
    ).status_code == 401
    assert (
        await client.post(
            "/api/v1/auth/login", json={"email": email, "password": "New example password 1234"}
        )
    ).status_code == 200


async def test_http_rate_limit_returns_retry_after(client: AsyncClient) -> None:
    for _ in range(30):
        response = await client.get("/api/v1/auth/me")
        assert response.status_code == 401
    response = await client.get("/api/v1/auth/me")
    assert response.status_code == 429 and int(response.headers["retry-after"]) > 0
