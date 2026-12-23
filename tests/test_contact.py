import uuid
from collections.abc import AsyncIterator
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import DBAPIError

from conftest import AuthDatabase, ReportingActors
from souplas.api.dependencies import get_auth_service
from souplas.domains.auth.errors import RateLimited
from souplas.domains.auth.security import utcnow
from souplas.domains.auth.service import AuthService
from souplas.domains.contact.service import ContactService
from souplas.domains.editorial.service import EditorialService
from souplas.main import create_app
from souplas.models.contact import ContactEvent, ContactMessage
from souplas.schemas.contact import ContactSubmission
from souplas.schemas.editorial import PublicationAction
from test_editorial import publication
from test_editorial_workflow import released


def message(**overrides):
    return {
        "request_id": str(uuid.uuid4()),
        "language": "fr",
        "name": "Lecteur fictif",
        "email": "lecteur@example.org",
        "subject": "Correction fictive",
        "message": "Un message fictif pour vérifier la réception privée.",
        **overrides,
    }


@pytest.fixture
async def client(auth_db: AuthDatabase) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def auth_override():
        async with auth_db.service() as auth:
            yield auth

    app.dependency_overrides[get_auth_service] = auth_override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        yield http


@pytest.mark.parametrize(
    "invalid",
    [
        {"name": " "},
        {"email": "invalid"},
        {"subject": " "},
        {"message": "court"},
        {"message": "x" * 10001},
        {"website": "https://spam.example.org"},
        {"language": "es"},
        {"status": "processed"},
    ],
)
def test_contact_validates_public_fields(invalid):
    with pytest.raises(ValidationError):
        ContactSubmission.model_validate(message(**invalid))


async def test_contact_reception_private_processing_and_history(
    client: AsyncClient,
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
):
    a = reporting_actors
    article = await released(auth_db, a)
    payload = message(publication_id=str(article.id))
    response = await client.post("/api/v1/contact/messages", json=payload)
    assert response.status_code == 201 and response.json() == {"reference": payload["request_id"]}
    assert response.headers["cache-control"] == "no-store"
    # A retry returns the same receipt without another message or event.
    assert (await client.post("/api/v1/contact/messages", json=payload)).json() == response.json()
    assert await auth_db.connection.scalar(select(func.count()).select_from(ContactMessage)) == 1
    assert await auth_db.connection.scalar(select(func.count()).select_from(ContactEvent)) == 1
    ciphertext = await auth_db.connection.scalar(select(ContactMessage.payload_ciphertext))
    assert payload["email"] not in ciphertext and payload["message"] not in ciphertext
    path = "/api/v1/editorial/contacts/" + payload["request_id"]
    assert (await client.get(path)).status_code == 401
    for actor in (a.reader, a.reporter, a.editor):
        assert (await client.get(path, headers=actor.headers)).status_code == 403
        assert (
            await client.get("/api/v1/editorial/contacts", headers=actor.headers)
        ).status_code == 403
        assert (
            await client.put(
                path, headers=actor.headers, json={"expected_version": 1, "status": "processed"}
            )
        ).status_code == 403
    detail = (await client.get(path, headers=a.admin.headers)).json()
    assert detail["message"] == payload["message"] and detail["email"] == payload["email"]
    assert detail["article_title"] == article.translations[0].title
    assert detail["article_version"] == article.published_version
    processed = await client.put(
        path, headers=a.admin.headers, json={"expected_version": 1, "status": "processed"}
    )
    assert processed.status_code == 200 and processed.json()["version"] == 2
    assert processed.json()["processed_by"] == str(a.admin.principal.user_id)
    assert (
        await client.put(
            path, headers=a.admin.headers, json={"expected_version": 1, "status": "new"}
        )
    ).status_code == 409
    assert (
        await client.get("/api/v1/editorial/contacts?status=new", headers=a.admin.headers)
    ).json()["total"] == 0
    assert (
        await client.get("/api/v1/editorial/contacts?status=processed", headers=a.admin.headers)
    ).json()["total"] == 1
    unchanged = await client.put(
        path, headers=a.admin.headers, json={"expected_version": 2, "status": "processed"}
    )
    assert unchanged.json()["version"] == 2
    reopened = await client.put(
        path, headers=a.super_admin.headers, json={"expected_version": 2, "status": "new"}
    )
    assert [event["action"] for event in reopened.json()["events"]] == [
        "contact.received",
        "contact.processed",
        "contact.reopened",
    ]
    async with auth_db.service() as auth:
        await EditorialService(auth).withdraw(
            a.super_admin.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Fin du test"),
        )
    assert (await client.get(path, headers=a.admin.headers)).json()["article_title"] == detail[
        "article_title"
    ]
    assert (await client.post("/api/v1/contact/messages", json=payload)).status_code == 201
    changed = {
        **payload,
        "email": "autre@example.org",
        "message": "Un autre message sous la même référence.",
    }
    assert (await client.post("/api/v1/contact/messages", json=changed)).status_code == 409
    audit = await client.get("/api/v1/audit/events?domain=contact", headers=a.super_admin.headers)
    assert audit.status_code == 200 and len(audit.json()) == 3
    assert payload["email"] not in audit.text and payload["message"] not in audit.text


async def test_private_or_missing_article_cannot_be_used_as_reference(
    client: AsyncClient,
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
):
    draft = await publication(auth_db, reporting_actors)
    assert (
        await client.post("/api/v1/contact/messages", json=message(publication_id=str(draft.id)))
    ).status_code == 404
    assert (
        await client.post(
            "/api/v1/contact/messages", json=message(publication_id=str(uuid.uuid4()))
        )
    ).status_code == 404
    assert await auth_db.connection.scalar(select(func.count()).select_from(ContactMessage)) == 0
    invalid = await client.post("/api/v1/contact/messages", json=message(email="invalid"))
    assert invalid.status_code == 422 and "Un message fictif" not in invalid.text


async def test_contact_limits_email_and_address_and_recovers_after_window(auth_db: AuthDatabase):
    now = [utcnow()]
    async with auth_db.factory() as session:
        service = ContactService(AuthService(session, auth_db.settings, clock=lambda: now[0]))
        for index in range(3):
            await service.submit(ContactSubmission.model_validate(message()), f"203.0.113.{index}")
        with pytest.raises(RateLimited):
            await service.submit(ContactSubmission.model_validate(message()), "203.0.113.4")
        for index in range(5):
            await service.submit(
                ContactSubmission.model_validate(message(email=f"reader{index}@example.org")),
                "203.0.113.20",
            )
        with pytest.raises(RateLimited):
            await service.submit(
                ContactSubmission.model_validate(message(email="reader99@example.org")),
                "203.0.113.20",
            )
        now[0] += timedelta(hours=1, seconds=1)
        await service.submit(ContactSubmission.model_validate(message()), "203.0.113.20")


async def test_contact_content_and_events_are_immutable(auth_db: AuthDatabase):
    async with auth_db.service() as auth:
        receipt = await ContactService(auth).submit(
            ContactSubmission.model_validate(message()), "test"
        )
    for mutation in (
        update(ContactMessage).values(payload_ciphertext="replacement"),
        delete(ContactMessage),
        update(ContactEvent).values(action="changed"),
        delete(ContactEvent),
    ):
        with pytest.raises(DBAPIError):
            async with auth_db.connection.begin_nested():
                await auth_db.connection.execute(mutation)
    assert await auth_db.connection.scalar(select(ContactMessage.id)) == receipt.reference
