import uuid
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


async def test_http_comment_review_reply_report_resolution_and_private_history(
    client: AsyncClient,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    path = BASE + f"/publications/{article.id}/comments"
    assert (await client.get(path)).json() == []
    assert (await client.post(path, json={"language": "fr", "body": "Texte"})).status_code == 401
    response = await client.post(
        path, headers=actors.reader.headers, json={"language": "fr", "body": "Mon avis"}
    )
    assert response.status_code == 201 and response.json()["status"] == "approved"
    item = response.json()
    identifier = item["id"]
    own = await client.get(BASE + "/comments/me", headers=actors.reader.headers)
    assert own.status_code == 200 and own.json()[0]["id"] == identifier
    assert (await client.get(BASE + f"/comments/{identifier}")).status_code == 200
    assert (
        await client.get(BASE + f"/comments/me/{identifier}", headers=actors.other.headers)
    ).status_code == 404
    queue = BASE + "/moderation/comments"
    assert (await client.get(queue, headers=actors.reader.headers)).status_code == 403
    published = await client.get(
        queue,
        headers=actors.editor.headers,
        params={"status": "approved", "publication_id": str(article.id), "language": "fr"},
    )
    assert [row["id"] for row in published.json()] == [identifier]
    public = await client.get(BASE + f"/comments/{identifier}")
    assert public.status_code == 200 and public.headers["cache-control"] == "no-store"
    assert not {"author_id", "source_revision", "moderated_by", "status"} & public.json().keys()
    assert (await client.get(path, params={"limit": 1, "offset": 1})).json() == []
    reply = await client.post(
        path,
        headers=actors.other.headers,
        json={"language": "fr", "body": "Reponse", "parent_id": identifier, "parent_version": 1},
    )
    assert reply.status_code == 201
    child = reply.json()["id"]
    assert (await client.get(path, params={"parent_id": identifier})).json()[0]["id"] == child
    report = await client.post(
        BASE + f"/comments/{identifier}/reports",
        headers=actors.reporter.headers,
        json={"expected_version": 1, "category": "abuse", "reason": "Motif"},
    )
    assert report.status_code == 201
    report_id = report.json()["id"]
    assert (await client.get(BASE + "/reports/me", headers=actors.other.headers)).json() == []
    assert (
        len((await client.get(BASE + "/reports/me", headers=actors.reporter.headers)).json()) == 1
    )
    assert (
        len((await client.get(BASE + "/moderation/reports", headers=actors.editor.headers)).json())
        == 1
    )
    resolved = await client.post(
        BASE + f"/moderation/reports/{report_id}/resolve",
        headers=actors.editor.headers,
        json={
            "expected_version": 1,
            "decision": "resolve",
            "reason": "Masque",
            "hide_comment": True,
            "comment_expected_version": 1,
        },
    )
    assert resolved.status_code == 200 and resolved.json()["status"] == "resolved"
    assert (await client.get(BASE + f"/comments/{identifier}")).status_code == 404
    assert (await client.get(BASE + f"/comments/{child}")).status_code == 404
    assert (
        await client.get(
            BASE + f"/moderation/reports/{report_id}/events", headers=actors.reader.headers
        )
    ).status_code == 403
    history = await client.get(
        BASE + f"/moderation/reports/{report_id}/events", headers=actors.admin.headers
    )
    assert [row["action"] for row in history.json()] == ["report.created", "report.resolved"]
    changed = await client.put(
        BASE + f"/comments/{identifier}",
        headers=actors.reader.headers,
        json={"expected_version": 2, "body": "Corrige"},
    )
    assert changed.status_code == 200 and changed.json()["status"] == "approved"
    deleted = await client.request(
        "DELETE",
        BASE + f"/comments/{identifier}",
        headers=actors.reader.headers,
        json={"expected_version": 3},
    )
    assert deleted.status_code == 200 and deleted.json()["status"] == "deleted"
    events = await client.get(queue + f"/{identifier}/events", headers=actors.editor.headers)
    assert len(events.json()) == 4


async def test_http_stale_versions_duplicate_reports_and_rate_limit(
    client: AsyncClient,
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    auth_db.settings = auth_db.settings.model_copy(update={"comments_write_limit": 1})
    path = BASE + f"/publications/{article.id}/comments"
    item = (
        await client.post(
            path, headers=actors.reader.headers, json={"language": "fr", "body": "Texte"}
        )
    ).json()
    limited = await client.post(
        path, headers=actors.reader.headers, json={"language": "fr", "body": "Encore"}
    )
    assert limited.status_code == 429 and limited.headers["retry-after"] == "300"
    identifier = item["id"]
    stale = await client.put(
        BASE + f"/comments/{identifier}",
        headers=actors.reader.headers,
        json={"expected_version": 2, "body": "Obsolete"},
    )
    assert stale.status_code == 409
    # Failed writes roll their throttle increment back.
    changed = await client.put(
        BASE + f"/comments/{identifier}",
        headers=actors.reader.headers,
        json={"expected_version": 1, "body": "Nouveau"},
    )
    assert changed.status_code == 200
    report_path = BASE + f"/comments/{identifier}/reports"
    data = {"expected_version": 2, "category": "spam", "reason": "Motif"}
    assert (
        await client.post(report_path, headers=actors.other.headers, json=data)
    ).status_code == 201
    # Increase only the test account limit to reach the uniqueness check rather than throttling.
    auth_db.settings = auth_db.settings.model_copy(update={"comments_write_limit": 10})
    assert (
        await client.post(report_path, headers=actors.other.headers, json=data)
    ).status_code == 409


@pytest.mark.parametrize(
    "suffix,method,payload",
    [
        ("/publications/{id}/comments", "POST", {"language": "fr", "body": "   "}),
        ("/publications/{id}/comments", "POST", {"language": "es", "body": "Texte"}),
        (
            "/publications/{id}/comments",
            "POST",
            {"language": "fr", "body": "Texte", "parent_id": str(uuid.uuid4())},
        ),
        (
            "/publications/{id}/comments",
            "POST",
            {"language": "fr", "body": "Texte", "status": "approved"},
        ),
        ("/comments/{id}", "PUT", {"expected_version": 0, "body": "Texte"}),
        ("/moderation/comments/{id}", "POST", {"expected_version": 1, "decision": "hide"}),
        ("/moderation/comments/{id}", "POST", {"expected_version": 1, "decision": "reject"}),
        (
            "/comments/{id}/reports",
            "POST",
            {"expected_version": 1, "category": "spam", "reason": ""},
        ),
        (
            "/moderation/reports/{id}/resolve",
            "POST",
            {
                "expected_version": 1,
                "decision": "dismiss",
                "reason": "Motif",
                "hide_comment": True,
                "comment_expected_version": 1,
            },
        ),
        (
            "/moderation/reports/{id}/resolve",
            "POST",
            {"expected_version": 1, "decision": "resolve", "reason": "Motif", "hide_comment": True},
        ),
    ],
)
async def test_http_rejects_invalid_inputs_without_echoing_body(
    client: AsyncClient,
    reporting_actors: ReportingActors,
    suffix: str,
    method: str,
    payload: dict[str, object],
) -> None:
    response = await client.request(
        method,
        BASE + suffix.format(id=uuid.uuid4()),
        headers=reporting_actors.editor.headers,
        json=payload,
    )
    assert response.status_code == 422
    assert all("input" not in error for error in response.json()["detail"])


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1", "language=es"])
async def test_http_public_pagination_and_language_validation(
    client: AsyncClient,
    query: str,
) -> None:
    response = await client.get(BASE + f"/publications/{uuid.uuid4()}/comments?{query}")
    assert response.status_code == 422


async def test_publication_like_is_unique_reversible_and_requires_a_account(
    client: AsyncClient,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    path = BASE + f"/publications/{article.id}/likes"
    own = path + "/me?language=fr"
    assert (await client.get(path, params={"language": "fr"})).json() == {"count": 0}
    assert (await client.put(own)).status_code == 401
    assert (await client.get(own)).status_code == 401
    headers = reporting_actors.reader.headers
    assert (await client.get(own, headers=headers)).json() == {"liked": False}
    assert (await client.put(own, headers=headers)).json() == {"liked": True}
    assert (await client.put(own, headers=headers)).json() == {"liked": True}
    assert (await client.get(path)).json() == {"count": 1}
    assert (await client.get(own, headers=headers)).json() == {"liked": True}
    assert (await client.delete(own, headers=headers)).json() == {"liked": False}
    assert (await client.delete(own, headers=headers)).json() == {"liked": False}
    assert (await client.get(path)).json() == {"count": 0}
    assert (await client.put(own, headers=headers)).json() == {"liked": True}
    assert (await client.get(path)).json() == {"count": 1}
    missing = BASE + f"/publications/{uuid.uuid4()}/likes"
    assert (await client.get(missing)).status_code == 404
    assert (await client.put(missing + "/me", headers=headers)).status_code == 404
