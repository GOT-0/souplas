import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError

from conftest import AuthDatabase, ReportingActors
from souplas.api.dependencies import get_auth_service, get_public_publications_service
from souplas.domains.auth.service import AuthService
from souplas.domains.editorial.public import PublicPublicationService
from souplas.main import create_app
from souplas.models.editorial import WithdrawalRequest
from souplas.models.identity import Permission, Role, RolePermission, UserRole
from test_editorial import accepted_report, publication
from test_editorial_workflow import released

PREFIX = "/api/v1/editorial/publications"


@pytest.mark.parametrize("endpoint", ["/api/v1/publications", "/api/v1/publications/search"])
@pytest.mark.parametrize(
    "filters",
    [
        {"geographic_scope": "national", "department_code": "HT-OU"},
        {"geographic_scope": "regional", "country_code": "FR"},
        {"geographic_scope": "international", "country_code": "HT"},
        {"geographic_scope": "international", "department_code": "HT-OU"},
        {"country_code": "FR", "continent": "Asia"},
        {"country_code": "ZZ"},
        {"published_from": "2026-12-20", "published_to": "2026-12-01"},
    ],
)
async def test_public_filter_combinations_are_validated_consistently(
    client: AsyncClient, endpoint: str, filters: dict[str, str]
) -> None:
    response = await client.get(endpoint, params=filters)
    assert response.status_code == 422


@pytest.mark.parametrize("endpoint", ["/api/v1/publications", "/api/v1/publications/search"])
async def test_public_filters_accept_compatible_geography_and_date_bounds(
    client: AsyncClient, endpoint: str
) -> None:
    response = await client.get(
        endpoint,
        params={
            "geographic_scope": "international",
            "country_code": "FR",
            "continent": "Europe",
            "published_from": "2026-12-01",
            "published_to": "2026-12-01",
        },
    )
    assert response.status_code == 200


async def test_assigned_translation_http_exposes_only_its_language(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await released(auth_db, actors)
    role_id = await auth_db.connection.scalar(select(Role.id).where(Role.code == "translator"))
    await auth_db.connection.execute(
        UserRole.__table__.insert().values(user_id=actors.reader.principal.user_id, role_id=role_id)
    )
    path = f"{PREFIX}/{article.id}"
    added = await client.post(
        path + "/translations",
        headers=actors.editor.headers,
        json={
            "expected_version": article.version,
            "language": "en",
            "slug": "water-access",
            "title": "Water access",
            "excerpt": "Draft",
            "body": "Draft body",
            "public_references": "Fiction : travail original pour le test.",
        },
    )
    assert added.status_code == 201
    assigned = await client.post(
        path + "/translations/en/assign",
        headers=actors.admin.headers,
        json={
            "expected_version": added.json()["version"],
            "assigned_to": str(actors.reader.principal.user_id),
            "source_version": 3,
        },
    )
    assert assigned.status_code == 200
    assert (await client.get(path, headers=actors.reader.headers)).status_code == 403
    assert (await client.get(path + "/revisions", headers=actors.reader.headers)).status_code == 403
    assert (
        await client.put(
            path + "/translations/en",
            headers=actors.reader.headers,
            json={
                "expected_version": assigned.json()["version"],
                "slug": "water-access",
                "title": "Leaked",
                "excerpt": "No",
                "body": "No",
                "public_references": "Fiction : travail original pour le test.",
            },
        )
    ).status_code == 403
    own = f"/api/v1/editorial/assigned-translations/{article.id}/en"
    scoped = await client.get(own, headers=actors.reader.headers)
    assert scoped.status_code == 200
    assert scoped.json()["reference"]["body"] == "Article redige"
    assert "translations" not in scoped.json()
    assert (
        await client.get(
            f"/api/v1/editorial/assigned-translations/{article.id}/fr",
            headers=actors.reader.headers,
        )
    ).status_code == 403


@pytest.mark.parametrize("outcome", ["accept", "refuse", "direct"])
async def test_withdrawal_request_lifecycle(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors, outcome: str
) -> None:
    actors = reporting_actors
    article = await released(auth_db, actors)
    path = f"{PREFIX}/{article.id}"
    public = "/api/v1/publications/fr/acces-eau"
    requests = path + "/withdrawal-requests"
    queue = "/api/v1/editorial/withdrawal-requests"
    data = {
        "expected_version": article.version,
        "reason": "Source à vérifier",
        "request_id": str(uuid.uuid4()),
    }
    assert (
        await client.post(requests, headers=actors.editor.headers, json=data)
    ).status_code == 403
    assert (await client.get(queue, headers=actors.reader.headers)).status_code == 403
    assert (
        await client.post(requests, headers=actors.admin.headers, json={**data, "reason": " "})
    ).status_code == 422
    created = await client.post(requests, headers=actors.admin.headers, json=data)
    assert created.status_code == 201
    request = created.json()
    assert request["public_version"] == article.published_version
    assert request["requested_by"] == str(actors.admin.principal.user_id)
    assert (await client.post(requests, headers=actors.admin.headers, json=data)).json() == request
    duplicate = await client.post(
        requests, headers=actors.admin.headers, json={**data, "request_id": str(uuid.uuid4())}
    )
    assert duplicate.status_code == 409
    pending = await client.get(
        queue, headers=actors.super_admin.headers, params={"status": "pending"}
    )
    assert [item["id"] for item in pending.json()] == [request["id"]]
    assert (await client.get(public)).status_code == 200
    current = (await client.get(path, headers=actors.editor.headers)).json()
    assert (current["status"], current["version"]) == ("published", article.version)
    reopened = await client.post(
        path + "/reopen",
        headers=actors.editor.headers,
        json={"expected_version": article.version, "reason": "Correction"},
    )
    assert reopened.status_code == 200
    decision_path = requests + "/" + request["id"] + "/decision"
    decision = {
        "decision": "refuse" if outcome == "refuse" else "accept",
        "reason": "Sources relues",
        "expected_version": article.version,
    }
    assert (
        await client.post(decision_path, headers=actors.admin.headers, json=decision)
    ).status_code == 403
    assert (
        await client.post(decision_path, headers=actors.super_admin.headers, json=decision)
    ).status_code == 409
    decision["expected_version"] = reopened.json()["version"]
    if outcome == "direct":
        direct = {k: v for k, v in decision.items() if k != "decision"}
        assert (
            await client.post(path + "/withdraw", headers=actors.admin.headers, json=direct)
        ).status_code == 403
        assert (
            await client.post(path + "/withdraw", headers=actors.super_admin.headers, json=direct)
        ).status_code == 200
    result = await client.post(decision_path, headers=actors.super_admin.headers, json=decision)
    assert result.status_code == 200
    assert (
        await client.post(decision_path, headers=actors.super_admin.headers, json=decision)
    ).json() == result.json()
    history = (
        await client.get(
            queue, headers=actors.admin.headers, params={"publication_id": str(article.id)}
        )
    ).json()
    assert len(history) == 1 and history[0]["decided_by"] == str(
        actors.super_admin.principal.user_id
    )
    assert history[0]["decision_reason"] == decision["reason"]
    assert history[0]["status"] == ("refused" if outcome == "refuse" else "accepted")
    assert (await client.get(public)).status_code == (200 if outcome == "refuse" else 404)
    assert (
        await client.get(queue, headers=actors.super_admin.headers, params={"status": "pending"})
    ).json() == []
    audit = await client.get(
        "/api/v1/audit/events",
        headers=actors.admin.headers,
        params={"domain": "editorial", "entity_id": str(article.id)},
    )
    assert audit.status_code == 200
    actions = [item["action"] for item in audit.json()]
    assert actions.count("withdrawal.requested") == 1
    assert (
        actions.count("withdrawal.refused" if outcome == "refuse" else "withdrawal.accepted") == 1
    )
    assert actions.count("publication.withdrawn") == (0 if outcome == "refuse" else 1)
    for mutation in (
        update(WithdrawalRequest)
        .values(reason="Réécriture")
        .where(WithdrawalRequest.id == uuid.UUID(request["id"])),
        delete(WithdrawalRequest).where(WithdrawalRequest.id == uuid.UUID(request["id"])),
    ):
        with pytest.raises(DBAPIError, match="history is immutable"):
            async with auth_db.connection.begin_nested():
                await auth_db.connection.execute(mutation)


@pytest.fixture
async def client(auth_db: AuthDatabase) -> AsyncIterator[AsyncClient]:
    application = create_app()

    async def service_override() -> AsyncIterator[AuthService]:
        async with auth_db.service() as service:
            yield service

    application.dependency_overrides[get_auth_service] = service_override

    async def public_override() -> AsyncIterator[PublicPublicationService]:
        async with auth_db.factory() as session:
            yield PublicPublicationService(session)

    application.dependency_overrides[get_public_publications_service] = public_override
    async with AsyncClient(
        transport=ASGITransport(app=application), base_url="http://test"
    ) as client:
        yield client


async def test_direct_article_can_resume_a_partial_draft_and_submit_without_reporting(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    editor = reporting_actors.editor
    await auth_db.connection.execute(
        delete(RolePermission).where(
            RolePermission.role_id
            == select(Role.id).where(Role.code == "editor").scalar_subquery(),
            RolePermission.permission_id
            == select(Permission.id)
            .where(Permission.code == "reporting.read_all")
            .scalar_subquery(),
        )
    )
    response = await client.post(
        PREFIX, headers=editor.headers, json={"title": "Écoles en Haïti", "language": "fr"}
    )
    assert response.status_code == 201
    draft = response.json()
    path = PREFIX + "/" + draft["id"]
    original = draft["translations"][0]
    assert draft["source_report_id"] is None and draft["source_report_version"] is None
    assert draft["created_by"] == str(editor.principal.user_id) and draft["status"] == "draft"
    assert original["slug"] == "ecoles-en-haiti" and original["excerpt"] == original["body"] == ""
    assert (await client.get(PREFIX, headers=editor.headers)).json()[0]["id"] == draft["id"]

    classified = await client.put(
        path + "/taxonomy",
        headers=editor.headers,
        json={"expected_version": 1, "geographic_scope": "national", "category": "education"},
    )
    assert classified.status_code == 200
    content = {
        "title": draft["title"],
        "slug": original["slug"],
        "excerpt": "La rentrée",
        "body": "",
        "public_references": "Fiction : travail original pour le test.",
        "expected_version": 2,
    }
    saved = await client.put(path + "/translations/fr", headers=editor.headers, json=content)
    assert saved.status_code == 200
    resumed = (await client.get(path, headers=editor.headers)).json()
    assert resumed["translations"][0]["excerpt"] == "La rentrée"
    assert (
        await client.post(path + "/submit", headers=editor.headers, json={"expected_version": 3})
    ).status_code == 409
    assert (
        await client.put(path + "/translations/fr", headers=editor.headers, json=content)
    ).status_code == 409
    content.update(body="Les classes reprennent lundi.", expected_version=3)
    assert (
        await client.put(path + "/translations/fr", headers=editor.headers, json=content)
    ).status_code == 200
    submitted = await client.post(
        path + "/submit", headers=editor.headers, json={"expected_version": 4}
    )
    assert submitted.status_code == 200 and submitted.json()["status"] == "submitted"
    assert (await client.get("/api/v1/publications/fr/ecoles-en-haiti")).status_code == 404
    history = (await client.get(path + "/revisions", headers=editor.headers)).json()
    assert history[0]["snapshot"]["translations"][0]["body"] == ""
    assert history[-1]["snapshot"]["translations"][0]["body"] == content["body"]
    assert (
        await client.get("/api/v1/reporting/reports", headers=reporting_actors.admin.headers)
    ).json() == []
    reviewed = await client.post(
        path + "/review",
        headers=reporting_actors.admin.headers,
        json={"expected_version": 5, "decision": "approve"},
    )
    assert reviewed.status_code == 200
    release = {
        "expected_version": reviewed.json()["version"],
        "confirm_publication": True,
        "selections": [{"language": "fr", "approved_version": reviewed.json()["version"]}],
    }
    assert (
        await client.post(path + "/publish", headers=reporting_actors.admin.headers, json=release)
    ).status_code == 403
    published = await client.post(
        path + "/publish", headers=reporting_actors.super_admin.headers, json=release
    )
    assert published.status_code == 200
    assert (await client.get("/api/v1/publications/fr/ecoles-en-haiti")).json()["body"] == content[
        "body"
    ]
    cards = (await client.get("/api/v1/publications/search", params={"q": "Écoles"})).json()[
        "items"
    ]
    assert cards[0]["author_display_name"] == "Reporting test"
    assert (
        await client.post(
            path + "/withdraw",
            headers=reporting_actors.admin.headers,
            json={"expected_version": published.json()["version"], "reason": "À vérifier"},
        )
    ).status_code == 403


async def test_direct_article_generated_slugs_and_permissions(
    client: AsyncClient, reporting_actors: ReportingActors
) -> None:
    actor = reporting_actors.editor
    data = {"title": "Débat public", "language": "fr"}
    for headers in ({}, reporting_actors.reader.headers, reporting_actors.reporter.headers):
        response = await client.post(PREFIX, headers=headers, json=data)
        assert response.status_code == (403 if headers else 401)
    for language, expected in (
        ("fr", "debat-public"),
        ("fr", "debat-public-2"),
        ("ht", "debat-public"),
    ):
        response = await client.post(
            PREFIX, headers=actor.headers, json={**data, "language": language}
        )
        assert (
            response.status_code == 201 and response.json()["translations"][0]["slug"] == expected
        )
    assert (
        await client.post(PREFIX, headers=actor.headers, json={**data, "slug": "debat-public"})
    ).status_code == 409


async def test_http_multilingual_edit_restore_and_revisions(
    client: AsyncClient,
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    report = await accepted_report(auth_db, actors)
    created = await client.post(
        PREFIX,
        headers=actors.editor.headers,
        json={
            "source_report_id": str(report.id),
            "language": "fr",
            "slug": "acces-eau",
            "title": "Acces a l'eau",
            "excerpt": "Enquete locale",
            "body": "Article redige",
            "public_references": "Fiction : travail original pour le test.",
        },
    )
    assert created.status_code == 201 and created.headers["cache-control"] == "no-store"
    article = created.json()
    article_path = PREFIX + "/" + article["id"]
    assert article["source_report_version"] == report.version
    assert article["title"] == "Acces a l'eau"
    assert article["created_by"] == str(actors.editor.principal.user_id)
    assert "Notes originales" not in created.text
    added = await client.post(
        article_path + "/translations",
        headers=actors.editor.headers,
        json={
            "expected_version": 1,
            "language": "ht",
            "slug": "akse-dlo",
            "title": "Akse ak dlo",
            "excerpt": "Anket lokal",
            "body": "Atik an kreyol",
            "public_references": "Fiction : travail original pour le test.",
        },
    )
    assert added.status_code == 201 and added.json()["languages"] == ["fr", "ht"]
    english = await client.post(
        article_path + "/translations",
        headers=actors.editor.headers,
        json={
            "expected_version": 2,
            "language": "en",
            "slug": "water-access",
            "title": "Water access",
            "excerpt": "Local investigation",
            "body": "Article in English",
            "public_references": "Fiction : travail original pour le test.",
        },
    )
    assert english.status_code == 201 and english.json()["version"] == 3
    stale = await client.put(
        article_path + "/translations/fr",
        headers=actors.editor.headers,
        json={
            "expected_version": 1,
            "slug": "change",
            "title": "Change",
            "excerpt": "X",
            "body": "X",
            "public_references": "Fiction : travail original pour le test.",
        },
    )
    assert stale.status_code == 409
    updated = await client.put(
        article_path + "/translations/fr",
        headers=actors.admin.headers,
        json={
            "expected_version": 3,
            "slug": "change",
            "title": "Change",
            "excerpt": "X",
            "body": "Change",
            "public_references": "Fiction : travail original pour le test.",
        },
    )
    assert updated.status_code == 200 and updated.json()["version"] == 4
    translated = await client.get(article_path + "/translations/ht", headers=actors.editor.headers)
    assert translated.status_code == 200 and translated.json()["body"] == "Atik an kreyol"
    restored = await client.post(
        article_path + "/restore",
        headers=actors.admin.headers,
        json={
            "expected_version": 4,
            "revision_version": 2,
            "reason": "Retour a la version bilingue",
        },
    )
    assert restored.status_code == 200 and restored.json()["version"] == 5
    assert restored.json()["languages"] == ["fr", "ht"]
    assert (
        await client.get(article_path + "/translations/en", headers=actors.editor.headers)
    ).status_code == 404
    assert (await client.get(article_path, headers=actors.editor.headers)).json() == restored.json()
    revisions = await client.get(article_path + "/revisions", headers=actors.editor.headers)
    assert revisions.status_code == 200 and len(revisions.json()) == 5
    earlier = await client.get(article_path + "/revisions/3", headers=actors.editor.headers)
    assert earlier.status_code == 200 and earlier.json()["snapshot"]["languages"] == [
        "en",
        "fr",
        "ht",
    ]
    events = await client.get(article_path + "/events", headers=actors.editor.headers)
    assert events.status_code == 200 and events.json()[-1]["action"] == "publication.restored"
    found = await client.get(PREFIX + "?language=ht", headers=actors.editor.headers)
    assert found.status_code == 200 and len(found.json()) == 1
    assert "translations" not in found.json()[0]
    assert (await client.get(PREFIX + "?language=en", headers=actors.editor.headers)).json() == []
    assert (
        await client.post(article_path + "/publish", headers=actors.admin.headers, json={})
    ).status_code == 422


async def test_http_editorial_access_and_untrusted_author_or_status_fields(
    client: AsyncClient,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    anonymous = await client.get(PREFIX, headers={"X-User-ID": str(actors.admin.principal.user_id)})
    assert anonymous.status_code == 401 and anonymous.headers["www-authenticate"] == "Bearer"
    for actor in (actors.reader, actors.reporter):
        denied = await client.get(PREFIX, headers=actor.headers)
        assert denied.status_code == 403 and denied.headers["cache-control"] == "no-store"
    forged = await client.post(
        PREFIX,
        headers=actors.editor.headers,
        json={
            "source_report_id": str(uuid.uuid4()),
            "language": "fr",
            "slug": "x",
            "title": "X",
            "excerpt": "X",
            "body": "X",
            "public_references": "Fiction : travail original pour le test.",
            "status": "published",
            "created_by": str(actors.admin.principal.user_id),
        },
    )
    assert forged.status_code == 422


@pytest.mark.parametrize(
    "invalid",
    [
        {"language": "es"},
        {"slug": "UPPERCASE"},
        {"slug": "bad/slug"},
        {"slug": "x" * 161},
        {"title": "   "},
        {"body": "   "},
        {"excerpt": " "},
    ],
)
async def test_http_editorial_validates_languages_slugs_and_empty_text(
    client: AsyncClient,
    reporting_actors: ReportingActors,
    invalid: dict[str, str],
) -> None:
    response = await client.post(
        PREFIX,
        headers=reporting_actors.editor.headers,
        json={
            "source_report_id": str(uuid.uuid4()),
            "language": "fr",
            "slug": "x",
            "title": "X",
            "excerpt": "X",
            "body": "X",
            "public_references": "Fiction : travail original pour le test.",
            **invalid,
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize("query", ["language=es", "limit=101", "offset=-1"])
async def test_http_editorial_validates_filters_and_pagination(
    client: AsyncClient,
    reporting_actors: ReportingActors,
    query: str,
) -> None:
    response = await client.get(PREFIX + "?" + query, headers=reporting_actors.editor.headers)
    assert response.status_code == 422


async def test_http_editorial_restoration_requires_version_and_reason(
    client: AsyncClient,
    reporting_actors: ReportingActors,
) -> None:
    for body in (
        {"expected_version": 1, "revision_version": 1},
        {"expected_version": 0, "revision_version": 1, "reason": "X"},
        {"expected_version": 1, "revision_version": 0, "reason": "X"},
    ):
        response = await client.post(
            PREFIX + f"/{uuid.uuid4()}/restore", headers=reporting_actors.editor.headers, json=body
        )
        assert response.status_code == 422


async def test_http_workflow_and_public_multilingual_content(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    path = PREFIX + f"/{article.id}"
    public_path = "/api/v1/publications"
    assert (await client.get(public_path)).json() == []
    assert (await client.get(public_path + "/fr/acces-eau")).status_code == 404
    added = await client.post(
        path + "/translations",
        headers=actors.editor.headers,
        json={
            "expected_version": 1,
            "language": "ht",
            "slug": "akse-dlo",
            "title": "Akse ak dlo",
            "excerpt": "Anket lokal",
            "body": "Atik an kreyol",
            "public_references": "Fiction : travail original pour le test.",
        },
    )
    assert added.status_code == 201
    submitted = await client.post(
        path + "/submit", headers=actors.editor.headers, json={"expected_version": 2}
    )
    assert submitted.status_code == 200 and submitted.json()["status"] == "submitted"
    queue = await client.get(PREFIX + "?status=submitted", headers=actors.admin.headers)
    assert len(queue.json()) == 1
    assert queue.json()[0]["title"] == article.translations[0].title
    self_review = await client.post(
        path + "/review",
        headers=actors.editor.headers,
        json={"expected_version": 3, "decision": "approve"},
    )
    assert self_review.status_code == 403
    reviewed = await client.post(
        path + "/review",
        headers=actors.admin.headers,
        json={"expected_version": 3, "decision": "approve"},
    )
    assert reviewed.status_code == 200 and reviewed.json()["version"] == 4
    denied = await client.post(
        path + "/publish",
        headers=actors.editor.headers,
        json={
            "expected_version": 4,
            "confirm_publication": True,
            "selections": [{"language": "fr", "approved_version": 4}],
        },
    )
    assert denied.status_code == 403
    published = await client.post(
        path + "/publish",
        headers=actors.super_admin.headers,
        json={
            "expected_version": 4,
            "confirm_publication": True,
            "selections": [{"language": "fr", "approved_version": 4}],
        },
    )
    assert published.status_code == 200 and published.json()["published_version"] == 4
    french = await client.get(public_path + "/fr/acces-eau")
    creole = await client.get(public_path + "/ht/akse-dlo")
    assert french.status_code == 200 and french.json()["body"] == "Article redige"
    assert creole.status_code == 404
    assigned = await client.post(
        path + "/translations/ht/assign",
        headers=actors.admin.headers,
        json={
            "expected_version": 5,
            "assigned_to": str(actors.editor.principal.user_id),
            "source_version": 4,
        },
    )
    assert assigned.status_code == 200
    submitted_translation = await client.post(
        f"/api/v1/editorial/assigned-translations/{article.id}/ht/submit",
        headers=actors.editor.headers,
        json={"expected_version": 6},
    )
    assert submitted_translation.status_code == 200
    reviewed_translation = await client.post(
        path + "/translations/ht/review",
        headers=actors.admin.headers,
        json={"expected_version": 7, "decision": "approve"},
    )
    assert reviewed_translation.status_code == 200
    published_translation = await client.post(
        path + "/translations/ht/publish",
        headers=actors.super_admin.headers,
        json={"expected_version": 8, "approved_version": 7, "confirm_publication": True},
    )
    assert published_translation.status_code == 200
    french = await client.get(public_path + "/fr/acces-eau")
    creole = await client.get(public_path + "/ht/akse-dlo")
    assert creole.status_code == 200 and creole.json()["body"] == "Atik an kreyol"
    assert french.headers["cache-control"] == "no-store"
    assert set(french.json()) == {
        "id",
        "language",
        "slug",
        "title",
        "excerpt",
        "body",
        "published_at",
        "media",
        "geographic_scope",
        "category",
        "topics",
        "country_code",
        "department_code",
        "locality",
        "continent",
        "available_languages",
        "body_document",
        "public_references",
        "references_document",
        "author_display_name",
        "public_updated_at",
        "publication_date_is_estimated",
    }
    assert french.json()["available_languages"] == {"fr": "acces-eau", "ht": "akse-dlo"}
    assert (await client.get(public_path + "/en/acces-eau")).status_code == 404
    listing = await client.get(public_path + "?language=ht&limit=1")
    assert len(listing.json()) == 1 and "body" not in listing.json()[0]
    assert (await client.get(public_path + "?offset=1")).json() == []
    assert (await client.get(public_path + "?language=en")).json() == []
    reopened = await client.post(
        path + "/reopen",
        headers=actors.editor.headers,
        json={"expected_version": 9, "reason": "Correction du texte"},
    )
    assert reopened.status_code == 200 and reopened.json()["status"] == "draft"
    assert (await client.get(public_path + "/fr/acces-eau")).status_code == 200
    withdrawn = await client.post(
        path + "/withdraw",
        headers=actors.super_admin.headers,
        json={"expected_version": 10, "reason": "Verifier les informations"},
    )
    assert withdrawn.status_code == 200 and withdrawn.json()["status"] == "withdrawn"
    hidden = await client.get(public_path + "/fr/acces-eau")
    assert hidden.status_code == 404 and hidden.headers["cache-control"] == "no-store"
    assert (await client.get(public_path)).json() == []


async def test_public_taxonomy_filters_use_approved_snapshot(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    path = f"{PREFIX}/{article.id}"
    taxonomy = await client.put(
        path + "/taxonomy",
        headers=actors.editor.headers,
        json={
            "expected_version": 1,
            "geographic_scope": "regional",
            "department_code": "HT-OU",
            "category": "societe",
            "topics": ["sante"],
        },
    )
    assert taxonomy.status_code == 200 and taxonomy.json()["version"] == 2
    assert taxonomy.json()["topics"] == ["sante"]
    checked = await client.get(
        PREFIX + "?geography_needs_review=false", headers=actors.editor.headers
    )
    unresolved = await client.get(
        PREFIX + "?geography_needs_review=true", headers=actors.editor.headers
    )
    assert len(checked.json()) == 1 and unresolved.json() == []
    assert (await client.get(path + "/events", headers=actors.editor.headers)).json()[-1][
        "action"
    ] == "taxonomy.updated"
    assert (
        await client.put(
            path + "/taxonomy",
            headers=actors.reader.headers,
            json={
                "expected_version": 2,
                "geographic_scope": "national",
                "category": "politique",
                "topics": [],
            },
        )
    ).status_code == 403
    assert (
        await client.put(
            path + "/taxonomy",
            headers=actors.editor.headers,
            json={
                "expected_version": 1,
                "geographic_scope": "regional",
                "department_code": "HT-OU",
                "category": "societe",
                "topics": [],
            },
        )
    ).status_code == 409
    for expected_version, endpoint, actor, body in (
        (2, "submit", actors.editor, {}),
        (3, "review", actors.admin, {"decision": "approve"}),
        (
            4,
            "publish",
            actors.super_admin,
            {
                "confirm_publication": True,
                "selections": [{"language": "fr", "approved_version": 4}],
            },
        ),
    ):
        response = await client.post(
            path + "/" + endpoint,
            headers=actor.headers,
            json={"expected_version": expected_version, **body},
        )
        assert response.status_code == 200
    public = "/api/v1/publications"
    for query in (
        "geographic_scope=regional",
        "geographic_scope=regional&category=societe",
        "department_code=HT-OU&country_code=HT",
        "topic=sante",
        "major_issues=true",
    ):
        listing = (await client.get(f"{public}?language=fr&{query}")).json()
        assert [row["id"] for row in listing] == [str(article.id)]
        assert listing[0]["topics"] == ["sante"]
    for query in (
        "geographic_scope=national",
        "category=politique",
        "topic=environnement",
        "language=ht",
        "offset=1",
    ):
        assert (await client.get(f"{public}?{query}")).json() == []
    assert (await client.get(public + "/fr/acces-eau")).json()["id"] == str(article.id)
    reopened = await client.post(
        path + "/reopen",
        headers=actors.admin.headers,
        json={"expected_version": 5, "reason": "Nouvelle classification"},
    )
    assert reopened.status_code == 200
    edited = await client.put(
        path + "/taxonomy",
        headers=actors.editor.headers,
        json={
            "expected_version": 6,
            "geographic_scope": "national",
            "category": "societe",
            "topics": ["faits-marquants"],
        },
    )
    assert edited.status_code == 200
    assert len((await client.get(public + "?geographic_scope=regional")).json()) == 1
    assert (await client.get(public + "?geographic_scope=national")).json() == []


async def test_three_geographic_scopes_can_be_published_and_filtered(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    examples = (
        ("regional", "HT-NE", None, "economie"),
        ("national", None, None, "economie"),
        ("international", None, "FR", "economie"),
    )
    for index, (scope, department, country, category) in enumerate(examples):
        report = await accepted_report(auth_db, actors)
        payload = {
            "source_report_id": str(report.id),
            "language": "fr",
            "slug": f"article-geographique-{index}",
            "title": f"Article geographique {index}",
            "excerpt": "Essai de classement",
            "body": "Contenu de test",
            "public_references": "Fiction : travail original pour le test.",
            "geographic_scope": scope,
            "category": category,
            "topics": ["environnement"],
        }
        if department:
            payload["department_code"] = department
        if country:
            payload["country_code"] = country
        created = await client.post(PREFIX, headers=actors.editor.headers, json=payload)
        assert created.status_code == 201, created.text
        path = f"{PREFIX}/{created.json()['id']}"
        for version, action, actor, extra in (
            (1, "submit", actors.editor, {}),
            (2, "review", actors.admin, {"decision": "approve"}),
            (
                3,
                "publish",
                actors.super_admin,
                {
                    "confirm_publication": True,
                    "selections": [{"language": "fr", "approved_version": 3}],
                },
            ),
        ):
            response = await client.post(
                f"{path}/{action}",
                headers=actor.headers,
                json={"expected_version": version, **extra},
            )
            assert response.status_code == 200, response.text

    search = "/api/v1/publications/search"
    for query, expected in (
        ({"geographic_scope": "regional", "department_code": "HT-NE"}, 1),
        ({"geographic_scope": "national", "country_code": "HT"}, 1),
        ({"geographic_scope": "international", "country_code": "FR"}, 1),
        ({"country_code": "FR", "continent": "Europe", "rubric": "economie"}, 1),
        ({"continent": "Asia"}, 0),
    ):
        response = await client.get(search, params=query)
        assert response.status_code == 200, response.text
        assert response.json()["total"] == expected
    countries = (await client.get("/api/v1/publications/geography/countries")).json()
    departments = (await client.get("/api/v1/publications/geography/departments")).json()
    assert len(countries) == 249
    assert len(departments) == 10


async def test_public_search_matches_accented_text_and_returns_cards(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    path = f"{PREFIX}/{article.id}"
    assert (
        await client.put(
            path + "/taxonomy",
            headers=actors.editor.headers,
            json={
                "expected_version": 1,
                "geographic_scope": "national",
                "category": "editorial",
                "topics": [],
            },
        )
    ).status_code == 200
    for version, endpoint, actor, payload in (
        (2, "submit", actors.editor, {}),
        (3, "review", actors.admin, {"decision": "approve"}),
        (
            4,
            "publish",
            actors.super_admin,
            {
                "confirm_publication": True,
                "selections": [{"language": "fr", "approved_version": 4}],
            },
        ),
    ):
        response = await client.post(
            path + "/" + endpoint,
            headers=actor.headers,
            json={"expected_version": version, **payload},
        )
        assert response.status_code == 200

    response = await client.get(
        "/api/v1/publications/search",
        params={"language": "fr", "q": "ENQUÊTE", "rubric": "editorial"},
    )
    assert response.status_code == 200
    page = response.json()
    assert page["total"] == 1 and len(page["items"]) == 1
    card = page["items"][0]
    assert card["title"] == "Acces a l'eau"
    assert card["author_display_name"] == "Reporting test"
    assert card["cover_media"] is None

    assert (
        await client.get("/api/v1/publications/search", params={"q": "nonexistent-title"})
    ).json()["total"] == 0


@pytest.mark.parametrize(
    ("path", "query"),
    [
        ("/api/v1/publications", "language=es"),
        ("/api/v1/publications", "limit=101"),
        ("/api/v1/publications", "limit=0"),
        ("/api/v1/publications", "offset=-1"),
        ("/api/v1/publications", "geographic_scope=world"),
        ("/api/v1/publications", "category=unknown"),
        ("/api/v1/publications", "topic=unknown"),
        ("/api/v1/publications/search", "rubric=unknown"),
    ],
)
async def test_http_publication_public_filters_validated(
    client: AsyncClient, path: str, query: str
) -> None:
    assert (await client.get(path + "?" + query)).status_code == 422


@pytest.mark.parametrize("operation", ["submit", "review", "publish", "reopen", "withdraw"])
async def test_http_workflow_rejects_anonymous_and_missing_version(
    client: AsyncClient, reporting_actors: ReportingActors, operation: str
) -> None:
    path = PREFIX + f"/{uuid.uuid4()}/{operation}"
    assert (await client.post(path, json={"expected_version": 1})).status_code == 401
    assert (
        await client.post(path, headers=reporting_actors.admin.headers, json={})
    ).status_code == 422
