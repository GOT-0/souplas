import secrets
import uuid
from collections.abc import AsyncIterator
from urllib.parse import parse_qs, urlparse

import pyotp
import pytest
from httpx import ASGITransport, AsyncClient

from conftest import AuthDatabase
from souplas.api.dependencies import (
    get_auth_service,
    get_public_community_service,
    get_public_publications_service,
)
from souplas.api.routes import auth as auth_routes
from souplas.domains.auth.service import AuthService
from souplas.domains.community.public import PublicCommunityService
from souplas.domains.editorial.public import PublicPublicationService
from souplas.main import create_app


@pytest.fixture
async def client(
    auth_db: AuthDatabase, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def auth_override() -> AsyncIterator[AuthService]:
        async with auth_db.service() as service:
            yield service

    async def publications_override() -> AsyncIterator[PublicPublicationService]:
        async with auth_db.factory() as session:
            yield PublicPublicationService(session)

    async def community_override() -> AsyncIterator[PublicCommunityService]:
        async with auth_db.factory() as session:
            yield PublicCommunityService(session)

    async def no_external_delivery() -> None:
        pass

    app.dependency_overrides[get_auth_service] = auth_override
    app.dependency_overrides[get_public_publications_service] = publications_override
    app.dependency_overrides[get_public_community_service] = community_override
    monkeypatch.setattr(auth_routes, "send_pending_mail", no_external_delivery)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


async def login(
    client: AsyncClient, email: str, password: str, *, internal: bool
) -> dict[str, str]:
    response = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200
    headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    if internal:
        assert response.json()["mfa_required"]
        setup = await client.post(
            "/api/v1/auth/mfa/setup", headers=headers, json={"password": password}
        )
        assert setup.status_code == 200
        secret = parse_qs(urlparse(setup.json()["provisioning_uri"]).query)["secret"][0]
        confirmed = await client.post(
            "/api/v1/auth/mfa/confirm", headers=headers, json={"code": pyotp.TOTP(secret).now()}
        )
        assert confirmed.status_code == 200
    return headers


async def register_and_approve(
    client: AsyncClient,
    admin_headers: dict[str, str],
    email: str,
    password: str,
    *,
    role: str | None = None,
) -> tuple[str, dict[str, str]]:
    registered = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": role or "Reader"},
    )
    assert registered.status_code == 202
    assert (
        await client.post("/api/v1/auth/login", json={"email": email, "password": password})
    ).status_code == 401
    directory = await client.get(
        "/api/v1/identity/users", headers=admin_headers, params={"query": email}
    )
    assert directory.status_code == 200 and len(directory.json()) == 1
    user = directory.json()[0]
    assert user["status"] == "pending"
    assert (
        await client.post(f"/api/v1/identity/users/{user['id']}/activate", headers=admin_headers)
    ).status_code == 204
    if role:
        assigned = await client.post(
            f"/api/v1/identity/users/{user['id']}/roles",
            headers=admin_headers,
            json={"role_code": role},
        )
        assert assigned.status_code == 201
    approved = await client.get(
        "/api/v1/identity/users", headers=admin_headers, params={"query": email}
    )
    assert approved.status_code == 200
    assert approved.json()[0]["admin_approved"]
    assert not approved.json()[0]["email_verified"]
    return user["id"], await login(client, email, password, internal=role is not None)


async def test_account_to_publication_and_moderated_reader_comment(
    client: AsyncClient, auth_db: AuthDatabase
) -> None:
    password = secrets.token_urlsafe(24)
    admin_email = f"journey-admin-{uuid.uuid4()}@example.org"
    async with auth_db.service() as service:
        await service.bootstrap_admin(admin_email, password, "Journey admin")
    admin = await login(client, admin_email, password, internal=True)

    reporter_id, reporter = await register_and_approve(
        client, admin, f"journey-reporter-{uuid.uuid4()}@example.org", password, role="reporter"
    )
    _, editor = await register_and_approve(
        client, admin, f"journey-editor-{uuid.uuid4()}@example.org", password, role="editor"
    )
    _, reader = await register_and_approve(
        client, admin, f"journey-reader-{uuid.uuid4()}@example.org", password
    )

    reporting = "/api/v1/reporting"
    directory = await client.get(reporting + "/reporters", headers=editor)
    assert directory.status_code == 200
    assert reporter_id in {row["user_id"] for row in directory.json()}
    proposal = await client.post(
        reporting + "/proposals",
        headers=reporter,
        json={"title": "Acces a l'eau", "summary": "Enquete de terrain"},
    )
    assert proposal.status_code == 201
    proposal_id = proposal.json()["id"]
    submitted = await client.post(
        reporting + f"/proposals/{proposal_id}/submit",
        headers=reporter,
        json={"expected_version": proposal.json()["version"]},
    )
    assert submitted.status_code == 200
    accepted = await client.post(
        reporting + f"/proposals/{proposal_id}/decision",
        headers=editor,
        json={
            "expected_version": submitted.json()["version"],
            "decision": "accept",
            "reporter_id": reporter_id,
        },
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "accepted"
    report = await client.post(
        reporting + "/reports",
        headers=reporter,
        json={
            "proposal_id": proposal_id,
            "title": "Rapport sur l'eau",
            "body": "Observations verifiees",
            "sources": [{"label": "Entretien", "notes": "Source confidentielle"}],
        },
    )
    assert report.status_code == 201
    report_id = report.json()["id"]
    submitted_report = await client.post(
        reporting + f"/reports/{report_id}/submit",
        headers=reporter,
        json={"expected_version": report.json()["version"]},
    )
    assert submitted_report.status_code == 200
    accepted_report = await client.post(
        reporting + f"/reports/{report_id}/review",
        headers=editor,
        json={"expected_version": submitted_report.json()["version"], "decision": "accept"},
    )
    assert accepted_report.status_code == 200 and accepted_report.json()["status"] == "accepted"

    editorial = "/api/v1/editorial/publications"
    article = await client.post(
        editorial,
        headers=editor,
        json={
            "source_report_id": report_id,
            "language": "fr",
            "slug": "enquete-eau",
            "title": "Enquete sur l'eau",
            "excerpt": "Le rapport publie",
            "body": "Contenu public verifie",
        },
    )
    assert article.status_code == 201
    article_id = article.json()["id"]
    public_url = "/api/v1/publications/fr/enquete-eau"
    assert (await client.get(public_url)).status_code == 404
    submitted_article = await client.post(
        editorial + f"/{article_id}/submit",
        headers=editor,
        json={"expected_version": article.json()["version"]},
    )
    assert submitted_article.status_code == 200
    reviewed = await client.post(
        editorial + f"/{article_id}/review",
        headers=admin,
        json={"expected_version": submitted_article.json()["version"], "decision": "approve"},
    )
    assert reviewed.status_code == 200
    published = await client.post(
        editorial + f"/{article_id}/publish",
        headers=admin,
        json={"expected_version": reviewed.json()["version"]},
    )
    assert published.status_code == 200
    public_article = await client.get(public_url)
    assert public_article.status_code == 200
    assert public_article.json()["body"] == "Contenu public verifie"
    assert "Source confidentielle" not in public_article.text
    assert (await client.get("/api/v1/reporting/reports", headers=reader)).status_code == 403

    comments_url = f"/api/v1/community/publications/{article_id}/comments"
    comment = await client.post(
        comments_url,
        headers=reader,
        json={"language": "fr", "body": "Merci pour ce reportage."},
    )
    assert comment.status_code == 201 and comment.json()["status"] == "pending"
    assert (await client.get(comments_url)).json() == []
    approved_comment = await client.post(
        f"/api/v1/community/moderation/comments/{comment.json()['id']}",
        headers=admin,
        json={"expected_version": comment.json()["version"], "decision": "approve"},
    )
    assert approved_comment.status_code == 200
    visible = await client.get(comments_url)
    assert visible.status_code == 200 and len(visible.json()) == 1
    assert visible.json()[0]["body"] == "Merci pour ce reportage."
