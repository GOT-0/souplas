import uuid

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from httpx import AsyncClient
from sqlalchemy import Connection, delete
from sqlalchemy.exc import DBAPIError

from conftest import AuthDatabase, ReportingActors
from souplas.db.base import Base
from souplas.domains.editorial.service import EditorialService
from souplas.models.editorial import HomepageSelectionEvent
from souplas.schemas.editorial import PublicationCreate, PublicationReview
from test_editorial_api import client as client
from test_editorial_workflow import approved, released


async def test_homepage_migration_matches_models(auth_db: AuthDatabase) -> None:
    def check(connection: Connection) -> None:
        context = MigrationContext.configure(
            connection, opts={"compare_type": True, "compare_server_default": True}
        )
        assert compare_metadata(context, Base.metadata) == []

    await auth_db.connection.run_sync(check)


async def test_homepage_selection_permissions_fallback_and_archive(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    public = "/api/v1/publications/homepage?language=fr"
    private = "/api/v1/editorial/homepage-selection"
    assert (await client.get(public)).json() == []
    assert (await client.get(private, headers=actors.editor.headers)).status_code == 403
    article = await released(auth_db, actors)
    automatic = (await client.get(public)).json()
    assert [item["id"] for item in automatic] == [str(article.id)]
    state = (await client.get(private, headers=actors.admin.headers)).json()
    assert state == {"version": 1, "publication_ids": []}
    body = {"expected_version": 1, "publication_ids": [str(article.id)]}
    assert (await client.put(private, headers=actors.editor.headers, json=body)).status_code == 403
    assert (await client.put(private, headers=actors.admin.headers, json=body)).status_code == 200
    assert [item["id"] for item in (await client.get(public)).json()] == [str(article.id)]
    with pytest.raises(DBAPIError, match="history is immutable"):
        async with auth_db.connection.begin_nested():
            await auth_db.connection.execute(delete(HomepageSelectionEvent))
    assert (await client.put(private, headers=actors.admin.headers, json=body)).status_code == 409
    assert (
        await client.put(
            private,
            headers=actors.admin.headers,
            json={"expected_version": 2, "publication_ids": [str(article.id)] * 2},
        )
    ).status_code == 409
    assert (
        await client.put(
            private,
            headers=actors.admin.headers,
            json={"expected_version": 2, "publication_ids": [str(uuid.uuid4())]},
        )
    ).status_code == 409
    assert (
        await client.put(
            private,
            headers=actors.admin.headers,
            json={"expected_version": 2, "publication_ids": [str(uuid.uuid4()) for _ in range(4)]},
        )
    ).status_code == 422
    withdrawn = await client.post(
        f"/api/v1/editorial/publications/{article.id}/withdraw",
        headers=actors.super_admin.headers,
        json={"expected_version": article.version, "reason": "Retrait éditorial"},
    )
    assert withdrawn.status_code == 200
    assert (await client.get(public)).json() == []
    assert (await client.get(private, headers=actors.admin.headers)).json()["publication_ids"] == []


async def test_homepage_selection_order_and_automatic_return(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    articles = []
    for slug in ("titre-ancien", "titre-milieu", "titre-recent"):
        approved_article = await approved(auth_db, actors, slug)
        async with auth_db.service() as auth:
            articles.append(
                await EditorialService(auth).publish(
                    actors.super_admin.principal, approved_article.id, approved_article.version
                )
            )
    private = "/api/v1/editorial/homepage-selection"
    public = "/api/v1/publications/homepage?language=fr"
    assert [item["id"] for item in (await client.get(public)).json()] == [
        str(article.id) for article in reversed(articles)
    ]
    order = [str(articles[index].id) for index in (0, 2, 1)]
    saved = await client.put(
        private,
        headers=actors.admin.headers,
        json={"expected_version": 1, "publication_ids": order},
    )
    assert saved.status_code == 200
    assert [item["id"] for item in (await client.get(public)).json()] == order
    reordered = [order[2], order[0]]
    assert (
        await client.put(
            private,
            headers=actors.admin.headers,
            json={"expected_version": 2, "publication_ids": reordered},
        )
    ).status_code == 200
    assert [item["id"] for item in (await client.get(public)).json()] == reordered
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        creole = await service.create(
            actors.editor.principal,
            PublicationCreate(
                language="ht",
                title="Atik kreyòl",
                excerpt="Rezime",
                body="Kontni",
                public_references="Fiksyon : travay orijinal pou tès la.",
                geographic_scope="national",
                category="politique",
            ),
        )
        creole = await service.submit(actors.editor.principal, creole.id, creole.version)
        creole = await service.review(
            actors.admin.principal,
            creole.id,
            PublicationReview(expected_version=creole.version, decision="approve"),
        )
        creole = await service.publish(actors.super_admin.principal, creole.id, creole.version)
    assert [
        item["id"]
        for item in (await client.get("/api/v1/publications/homepage?language=ht")).json()
    ] == [str(creole.id)]
    assert (
        await client.put(
            private,
            headers=actors.admin.headers,
            json={"expected_version": 3, "publication_ids": []},
        )
    ).status_code == 200
    assert [item["id"] for item in (await client.get(public)).json()] == [
        str(article.id) for article in reversed(articles)
    ]
