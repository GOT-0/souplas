from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

from conftest import AuthDatabase, ReportingActors
from souplas.api.dependencies import get_auth_service
from souplas.domains.auth.service import AuthService
from souplas.main import create_app

PREFIX = "/api/v1/reporting"


@pytest.fixture
async def client(auth_db: AuthDatabase) -> AsyncIterator[AsyncClient]:
    application = create_app()

    async def service_override() -> AsyncIterator[AuthService]:
        async with auth_db.service() as service:
            yield service

    application.dependency_overrides[get_auth_service] = service_override
    async with AsyncClient(
        transport=ASGITransport(app=application), base_url="http://test"
    ) as client:
        yield client


async def test_http_reporting_workflow_and_confidentiality(
    client: AsyncClient,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    directory = await client.get(PREFIX + "/reporters", headers=actors.editor.headers)
    assert directory.status_code == 200
    assert {row["user_id"] for row in directory.json()} == {
        str(actors.reporter.principal.user_id),
        str(actors.other.principal.user_id),
        str(actors.admin.principal.user_id),
        str(actors.super_admin.principal.user_id),
    }
    assert all(set(row) == {"user_id", "display_name"} for row in directory.json())
    subject = await client.post(
        PREFIX + "/proposals",
        headers=actors.reporter.headers,
        json={"title": "Acces a l'eau", "summary": "Enquete locale"},
    )
    assert subject.status_code == 201 and subject.headers["cache-control"] == "no-store"
    subject_id = subject.json()["id"]
    assert subject.json()["author_id"] == str(actors.reporter.principal.user_id)
    hidden = await client.get(PREFIX + f"/proposals/{subject_id}", headers=actors.other.headers)
    assert hidden.status_code == 404
    submitted = await client.post(
        PREFIX + f"/proposals/{subject_id}/submit",
        headers=actors.reporter.headers,
        json={"expected_version": 1},
    )
    assert submitted.status_code == 200 and submitted.json()["status"] == "submitted"
    accepted = await client.post(
        PREFIX + f"/proposals/{subject_id}/decision",
        headers=actors.editor.headers,
        json={
            "expected_version": 2,
            "decision": "accept",
            "reporter_id": str(actors.reporter.principal.user_id),
        },
    )
    assert accepted.status_code == 200 and accepted.json()["status"] == "accepted"
    report = await client.post(
        PREFIX + "/reports",
        headers=actors.reporter.headers,
        json={
            "proposal_id": subject_id,
            "title": "Rapport",
            "body": "Observations documentees",
            "sources": [{"label": "Entretien", "notes": "Notes reservees a l'equipe"}],
        },
    )
    assert report.status_code == 201 and report.json()["version"] == 1
    report_id = report.json()["id"]
    for suffix in ("", "/revisions"):
        hidden = await client.get(
            PREFIX + f"/reports/{report_id}" + suffix, headers=actors.other.headers
        )
        assert hidden.status_code == 404 and "Notes reservees" not in hidden.text
    assert (await client.get(PREFIX + "/reports", headers=actors.other.headers)).json() == []
    edited = await client.put(
        PREFIX + f"/reports/{report_id}",
        headers=actors.reporter.headers,
        json={
            "expected_version": 1,
            "title": "Rapport precise",
            "body": "Nouvelles observations",
            "sources": [{"label": "Bulletin", "url": "https://example.org"}],
        },
    )
    assert edited.status_code == 200 and edited.json()["version"] == 2
    conflict = await client.post(
        PREFIX + f"/reports/{report_id}/submit",
        headers=actors.reporter.headers,
        json={"expected_version": 1},
    )
    assert conflict.status_code == 409
    submitted = await client.post(
        PREFIX + f"/reports/{report_id}/submit",
        headers=actors.reporter.headers,
        json={"expected_version": 2},
    )
    assert submitted.status_code == 200 and submitted.json()["status"] == "submitted"
    reviewed = await client.post(
        PREFIX + f"/reports/{report_id}/review",
        headers=actors.editor.headers,
        json={"expected_version": 3, "decision": "accept"},
    )
    assert reviewed.status_code == 200 and reviewed.json()["status"] == "accepted"
    revisions = await client.get(
        PREFIX + f"/reports/{report_id}/revisions", headers=actors.reporter.headers
    )
    assert revisions.status_code == 200 and len(revisions.json()) == 4
    assert revisions.json()[0]["snapshot"]["sources"][0]["notes"] == "Notes reservees a l'equipe"
    assignments = await client.get(
        PREFIX + f"/proposals/{subject_id}/assignments", headers=actors.editor.headers
    )
    assert assignments.status_code == 200 and len(assignments.json()) == 1
    events = await client.get(
        PREFIX + f"/proposals/{subject_id}/events", headers=actors.editor.headers
    )
    assert events.status_code == 200 and any(
        event["action"] == "report.accepted" for event in events.json()
    )


async def test_http_reporting_denies_anonymous_reader_and_privilege_fields(
    client: AsyncClient,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    assert (
        await client.get(PREFIX + "/reporters", headers=actors.reporter.headers)
    ).status_code == 403
    anonymous = await client.get(
        PREFIX + "/proposals", headers={"X-User-ID": str(actors.admin.principal.user_id)}
    )
    assert anonymous.status_code == 401 and anonymous.headers["www-authenticate"] == "Bearer"
    assert (await client.get(PREFIX + "/reports", headers=actors.reader.headers)).status_code == 403
    response = await client.post(
        PREFIX + "/proposals",
        headers=actors.reporter.headers,
        json={
            "title": "X",
            "summary": "X",
            "author_id": str(actors.admin.principal.user_id),
            "status": "accepted",
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "path,query",
    [
        ("/proposals", "limit=101"),
        ("/reports", "offset=-1"),
        ("/proposals", "status=published"),
        ("/reports", "status=published"),
    ],
)
async def test_http_reporting_validates_pagination_and_filters(
    client: AsyncClient,
    reporting_actors: ReportingActors,
    path: str,
    query: str,
) -> None:
    response = await client.get(
        PREFIX + path + "?" + query, headers=reporting_actors.editor.headers
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "payload",
    [
        {"title": "   ", "summary": "X"},
        {"title": "X", "summary": "   "},
        {"title": "X" * 201, "summary": "X"},
    ],
)
async def test_http_reporting_rejects_empty_or_oversized_input(
    client: AsyncClient,
    reporting_actors: ReportingActors,
    payload: dict[str, str],
) -> None:
    response = await client.post(
        PREFIX + "/proposals", headers=reporting_actors.reporter.headers, json=payload
    )
    assert response.status_code == 422
