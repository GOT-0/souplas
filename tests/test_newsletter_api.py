import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from conftest import AuthDatabase, ReportingActors
from souplas.api.dependencies import get_auth_service
from souplas.domains.auth.service import AuthService
from souplas.main import create_app
from souplas.models.newsletter import NewsletterSubscriber
from test_editorial_workflow import released
from test_newsletter import confirmation_token, content

BASE = "/api/v1/newsletter"


@pytest.fixture
async def client(auth_db: AuthDatabase) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def override() -> AsyncIterator[AuthService]:
        async with auth_db.service() as auth:
            yield auth

    app.dependency_overrides[get_auth_service] = override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        yield http


async def test_http_double_optin_private_campaign_queue_and_unsubscribe(
    client: AsyncClient,
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    response = await client.post(
        BASE + "/subscribe",
        json={"email": "newsletter@example.org", "language": "fr", "consent": True},
    )
    assert response.status_code == 202 and response.headers["cache-control"] == "no-store"
    assert "newsletter@example.org" not in response.text and "token" not in response.json()
    token = await confirmation_token(auth_db)
    page = await client.get(BASE + "/confirm")
    assert page.status_code == 200 and page.headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
    assert await auth_db.connection.scalar(select(NewsletterSubscriber.status)) == "pending"
    confirmed = await client.post(BASE + "/confirm", json={"token": token})
    assert confirmed.status_code == 200 and token not in confirmed.text
    assert (await client.post(BASE + "/confirm", json={"token": token})).status_code == 400
    active_repeat = await client.post(
        BASE + "/subscribe", json={"email": "newsletter@example.org", "consent": True}
    )
    assert active_repeat.json() == response.json()
    article = await released(auth_db, actors)
    campaigns = BASE + "/campaigns"
    data = content(article).model_dump(mode="json")
    assert (await client.post(campaigns, json=data)).status_code == 401
    assert (
        await client.post(campaigns, json=data, headers=actors.reader.headers)
    ).status_code == 403
    draft = await client.post(campaigns, json=data, headers=actors.editor.headers)
    assert draft.status_code == 201
    identifier = draft.json()["id"]
    path = campaigns + f"/{identifier}"
    assert (await client.get(campaigns, headers=actors.editor.headers)).json()[0][
        "id"
    ] == identifier
    assert (await client.get(path, headers=actors.editor.headers)).status_code == 200
    assert (
        await client.post(
            path + "/queue", json={"expected_version": 1}, headers=actors.editor.headers
        )
    ).status_code == 403
    queued = await client.post(
        path + "/queue", json={"expected_version": 1}, headers=actors.admin.headers
    )
    assert queued.status_code == 200 and queued.json()["deliveries"] == {"pending": 1}
    assert "newsletter@example.org" not in queued.text
    assert (
        await client.get(BASE + "/subscribers", headers=actors.editor.headers)
    ).status_code == 403
    subscribers = await client.get(
        BASE + "/subscribers?status=active&language=fr", headers=actors.admin.headers
    )
    subscriber = subscribers.json()[0]
    assert subscriber["email"] == "newsletter@example.org" and "unsubscribe_hash" not in subscriber
    events = await client.get(
        BASE + f"/subscribers/{subscriber['id']}/events", headers=actors.admin.headers
    )
    assert len(events.json()) == 2
    cancelled = await client.post(
        path + "/cancel",
        headers=actors.admin.headers,
        json={"expected_version": 2, "reason": "Edition annulee"},
    )
    assert cancelled.status_code == 200 and cancelled.json()["deliveries"] == {"discarded": 1}
    history = await client.get(path + "/events", headers=actors.editor.headers)
    assert [event["action"] for event in history.json()] == [
        "campaign.created",
        "campaign.queued",
        "campaign.cancelled",
    ]
    # The action page GET never changes state; only the explicit token-bearing POST does.
    assert (await client.get(BASE + "/unsubscribe")).status_code == 200
    assert await auth_db.connection.scalar(select(NewsletterSubscriber.status)) == "active"
    from souplas.domains.auth.security import decrypt

    ciphertext = await auth_db.connection.scalar(
        select(NewsletterSubscriber.unsubscribe_ciphertext)
    )
    unsubscribe = decrypt(auth_db.settings, ciphertext)
    assert (
        await client.post(BASE + "/unsubscribe", json={"token": unsubscribe})
    ).status_code == 200
    assert (
        await client.post(BASE + "/unsubscribe", json={"token": unsubscribe})
    ).status_code == 200


async def test_http_public_throttle_and_generic_address_requests(client: AsyncClient) -> None:
    for _ in range(30):
        response = await client.post(
            BASE + "/subscribe", json={"email": "newsletter@example.org", "consent": True}
        )
        assert response.status_code == 202
    limited = await client.post(
        BASE + "/subscribe", json={"email": "newsletter@example.org", "consent": True}
    )
    assert limited.status_code == 429 and limited.headers["retry-after"] == "60"


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "newsletter@example.org"},
        {"email": "newsletter@example.org", "consent": False},
        {"email": "newsletter@example.org", "consent": 1},
        {"email": "newsletter@example.org", "consent": "true"},
        {"email": "invalid", "consent": True},
        {"email": "newsletter@example.org", "consent": True, "language": "es"},
        {"email": "newsletter@example.org", "consent": True, "status": "active"},
    ],
)
async def test_http_requires_explicit_consent_and_valid_language(
    client: AsyncClient, payload: dict[str, object]
) -> None:
    response = await client.post(BASE + "/subscribe", json=payload)
    assert response.status_code == 422
    assert all("input" not in error for error in response.json()["detail"])


@pytest.mark.parametrize(
    "change",
    [
        {"subject": "Header\r\nInjection"},
        {"publication_ids": []},
        {"subject": "   "},
        {"publication_ids": [str(uuid.UUID(int=1)), str(uuid.UUID(int=1))]},
        {"status": "queued"},
    ],
)
async def test_http_campaign_validation(
    client: AsyncClient, reporting_actors: ReportingActors, change: dict[str, object]
) -> None:
    payload = {
        "language": "fr",
        "subject": "Edition",
        "introduction": "Nouvelles",
        "publication_ids": [str(uuid.uuid4())],
        **change,
    }
    response = await client.post(
        BASE + "/campaigns", headers=reporting_actors.editor.headers, json=payload
    )
    assert response.status_code == 422


async def test_http_invalid_tokens_and_unknown_campaigns_are_safe(
    client: AsyncClient,
    reporting_actors: ReportingActors,
) -> None:
    invalid = "invalid-newsletter-token-for-testing"
    for path in ("/confirm", "/unsubscribe"):
        response = await client.post(BASE + path, json={"token": invalid})
        assert response.status_code == 400 and invalid not in response.text
    unknown = await client.get(
        BASE + f"/campaigns/{uuid.uuid4()}", headers=reporting_actors.editor.headers
    )
    assert unknown.status_code == 404


async def test_http_campaign_edit_requires_current_version(
    client: AsyncClient,
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    article = await released(auth_db, reporting_actors)
    data = content(article).model_dump(mode="json")
    draft = await client.post(
        BASE + "/campaigns", headers=reporting_actors.editor.headers, json=data
    )
    path = BASE + f"/campaigns/{draft.json()['id']}"
    changed = await client.put(
        path,
        headers=reporting_actors.editor.headers,
        json={**data, "subject": "Nouvelle edition", "expected_version": 1},
    )
    assert changed.status_code == 200 and changed.json()["version"] == 2
    stale = await client.put(
        path, headers=reporting_actors.editor.headers, json={**data, "expected_version": 1}
    )
    assert stale.status_code == 409
