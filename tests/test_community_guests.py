import secrets
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from conftest import AuthDatabase, ReportingActors
from souplas.api.dependencies import get_auth_service, get_public_community_service
from souplas.domains.auth.service import AuthService
from souplas.domains.community.public import PublicCommunityService
from souplas.main import create_app
from souplas.schemas.editorial import PublicationResponse
from test_editorial_workflow import released

BASE = "/api/v1/community"


@pytest.fixture
async def client(auth_db: AuthDatabase) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def auth_override() -> AsyncIterator[AuthService]:
        async with auth_db.service() as auth:
            yield auth

    async def public_override() -> AsyncIterator[PublicCommunityService]:
        async with auth_db.factory() as session:
            yield PublicCommunityService(session)

    app.dependency_overrides[get_auth_service] = auth_override
    app.dependency_overrides[get_public_community_service] = public_override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        yield http


@pytest.fixture
async def article(auth_db: AuthDatabase, reporting_actors: ReportingActors) -> PublicationResponse:
    return await released(auth_db, reporting_actors)


async def test_guest_comment_reply_report_like_and_post_publication_moderation(
    client: AsyncClient, article: PublicationResponse, reporting_actors: ReportingActors
) -> None:
    first = {"X-Guest-Token": secrets.token_urlsafe(32)}
    second = {"X-Guest-Token": secrets.token_urlsafe(32)}
    comments_path = f"{BASE}/guest/publications/{article.id}/comments"
    created = await client.post(
        comments_path,
        headers=first,
        json={"language": "fr", "body": "Une idée intéressante", "pseudonym": "Visiteur"},
    )
    assert created.status_code == 201
    comment = created.json()
    assert comment["status"] == "approved"
    assert comment["author_id"] is None
    public = await client.get(f"{BASE}/publications/{article.id}/comments")
    assert public.status_code == 200
    assert [item["id"] for item in public.json()] == [comment["id"]]
    assert "guest_hash" not in public.json()[0]

    reply = await client.post(
        comments_path,
        headers=second,
        json={
            "language": "fr", "body": "Merci", "pseudonym": "Lectrice",
            "parent_id": comment["id"], "parent_version": comment["version"],
        },
    )
    assert reply.status_code == 201 and reply.json()["status"] == "approved"
    children = await client.get(
        f"{BASE}/publications/{article.id}/comments", params={"parent_id": comment["id"]}
    )
    assert [item["id"] for item in children.json()] == [reply.json()["id"]]

    report_path = f"{BASE}/guest/comments/{comment['id']}/reports"
    report_body = {
        "expected_version": comment["version"], "category": "spam", "reason": "À vérifier",
    }
    assert (await client.post(report_path, headers=first, json=report_body)).status_code == 409
    assert (await client.post(report_path, headers=second, json=report_body)).status_code == 201
    assert (await client.post(report_path, headers=second, json=report_body)).status_code == 409

    likes = f"{BASE}/guest/publications/{article.id}/likes/me?language=fr"
    assert (await client.put(likes, headers=first)).json() == {"liked": True}
    assert (await client.put(likes, headers=first)).json() == {"liked": True}
    assert (await client.get(f"{BASE}/publications/{article.id}/likes")).json() == {"count": 1}
    assert (await client.delete(likes, headers=first)).json() == {"liked": False}
    assert (await client.get(f"{BASE}/publications/{article.id}/likes")).json() == {"count": 0}

    moderation = f"{BASE}/moderation/comments/{comment['id']}"
    hidden = await client.post(
        moderation, headers=reporting_actors.editor.headers,
        json={"expected_version": 1, "decision": "hide", "reason": "Contenu inapproprié"},
    )
    assert hidden.status_code == 200 and hidden.json()["status"] == "hidden"
    assert (await client.get(f"{BASE}/comments/{comment['id']}")).status_code == 404
    restored = await client.post(
        moderation, headers=reporting_actors.editor.headers,
        json={"expected_version": 2, "decision": "approve"},
    )
    assert restored.status_code == 200 and restored.json()["status"] == "approved"
    deleted = await client.post(
        moderation, headers=reporting_actors.editor.headers,
        json={"expected_version": 3, "decision": "delete", "reason": "Retrait définitif"},
    )
    assert deleted.status_code == 200 and deleted.json()["status"] == "deleted"
    assert (await client.get(f"{BASE}/comments/{comment['id']}")).status_code == 404
