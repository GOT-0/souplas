import uuid
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import AnyHttpUrl
from starlette.responses import Response
from starlette.types import Receive, Scope, Send

from conftest import AuthDatabase, ReportingActors
from souplas.api.dependencies import (
    get_auth_service,
    get_public_media_service,
    get_public_publications_service,
)
from souplas.api.media_limits import MediaUploadLimitMiddleware
from souplas.core.config import get_settings
from souplas.domains.auth.service import AuthService
from souplas.domains.editorial.public import PublicPublicationService
from souplas.domains.editorial.service import EditorialService
from souplas.domains.media.service import PublicMediaService
from souplas.main import create_app
from souplas.schemas.editorial import PublicationAction
from souplas.schemas.media import MediaAttach
from test_editorial import publication
from test_media import image_bytes, publish_article, upload_image


@pytest.fixture
async def client(auth_db: AuthDatabase) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def auth_override() -> AsyncIterator[AuthService]:
        async with auth_db.service() as auth:
            yield auth

    async def public_override() -> AsyncIterator[PublicMediaService]:
        async with auth_db.factory() as session:
            yield PublicMediaService(session, auth_db.settings)

    async def publications_override() -> AsyncIterator[PublicPublicationService]:
        async with auth_db.factory() as session:
            yield PublicPublicationService(session)

    app.dependency_overrides[get_auth_service] = auth_override
    app.dependency_overrides[get_public_media_service] = public_override
    app.dependency_overrides[get_public_publications_service] = publications_override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        yield http


async def test_http_media_import_preview_attach_publish_and_withdraw(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    uploaded = await client.post(
        "/api/v1/media",
        headers=actors.reporter.headers,
        files={"file": ("../../camera.jpg", image_bytes(), "text/html")},
        data={"title": "Photo", "credit": "Photographe", "license": "Droits accordes"},
    )
    assert uploaded.status_code == 201
    asset = uploaded.json()
    assert asset["content_type"] == "image/png"
    assert "storage_key" not in asset and "camera.jpg" not in uploaded.text
    path = f"/api/v1/media/{asset['id']}"
    assert (await client.get(path + "/content")).status_code == 404
    assert (await client.get(path + "/preview")).status_code == 401
    assert (await client.get(path, headers=actors.other.headers)).status_code == 404
    assert (await client.get(path, headers=actors.editor.headers)).status_code == 200
    preview = await client.get(path + "/preview", headers=actors.reporter.headers)
    assert preview.status_code == 200 and preview.headers["x-content-type-options"] == "nosniff"
    assert (
        preview.headers["content-type"] == "image/png"
        and preview.headers["cache-control"] == "no-store"
    )
    assert (await client.get("/api/v1/media", headers=actors.other.headers)).json() == []
    assert len((await client.get("/api/v1/media", headers=actors.editor.headers)).json()) == 1
    article = await publication(auth_db, actors)
    editorial = f"/api/v1/editorial/publications/{article.id}"
    attached = await client.post(
        editorial + "/media",
        headers=actors.editor.headers,
        json={
            "expected_version": 1,
            "media_id": asset["id"],
            "language": "fr",
            "position": 0,
            "is_cover": True,
            "alt_text": "Vue du quartier",
            "caption": "Vue generale",
        },
    )
    assert attached.status_code == 201 and attached.json()["version"] == 2
    changed = await client.put(
        editorial + f"/media/fr/{asset['id']}",
        headers=actors.editor.headers,
        json={
            "expected_version": 2,
            "position": 0,
            "is_cover": True,
            "alt_text": "Vue du quartier",
            "caption": "Legende relue",
        },
    )
    assert changed.status_code == 200 and changed.json()["version"] == 3
    for suffix, actor, body in (
        ("submit", actors.editor, {"expected_version": 3}),
        ("review", actors.admin, {"expected_version": 4, "decision": "approve"}),
        (
            "publish",
            actors.super_admin,
            {
                "expected_version": 5,
                "confirm_publication": True,
                "selections": [{"language": "fr", "approved_version": 5}],
            },
        ),
    ):
        assert (
            await client.post(editorial + "/" + suffix, headers=actor.headers, json=body)
        ).status_code == 200
    public = await client.get("/api/v1/publications/fr/acces-eau")
    assert public.status_code == 200 and public.json()["media"][0]["caption"] == "Legende relue"
    content = await client.get(public.json()["media"][0]["url"])
    assert content.status_code == 200 and content.content == preview.content
    assert content.headers["content-disposition"] == "inline"
    withdrawn = await client.post(
        editorial + "/withdraw",
        headers=actors.super_admin.headers,
        json={"expected_version": 6, "reason": "Retrait"},
    )
    assert withdrawn.status_code == 200
    assert (await client.get(path + "/content")).status_code == 404
    assert (await client.get(path + "/preview", headers=actors.editor.headers)).status_code == 200


@pytest.mark.parametrize("payload", [b"<svg></svg>", image_bytes("GIF"), b"broken image"])
async def test_http_invalid_media_upload_creates_no_file(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors, payload: bytes
) -> None:
    response = await client.post(
        "/api/v1/media",
        headers=reporting_actors.reporter.headers,
        files={"file": ("picture.png", payload, "image/png")},
        data={"title": "Photo", "credit": "Auteur", "license": "Droits"},
    )
    assert response.status_code == 422
    assert not auth_db.settings.media_storage_path.exists()


async def test_http_upload_requires_session_permission_and_rights_metadata(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    for headers, expected in (({}, 401), (reporting_actors.reader.headers, 403)):
        response = await client.post(
            "/api/v1/media",
            headers=headers,
            files={"file": ("image.png", image_bytes(), "image/png")},
            data={"title": "Titre", "credit": "Credit", "license": "Droits"},
        )
        assert response.status_code == expected
    for data in (
        {"title": "Titre", "credit": "Credit"},
        {"title": " ", "credit": "Credit", "license": "Droits"},
        {"title": "Titre", "credit": "", "license": "Droits"},
    ):
        response = await client.post(
            "/api/v1/media",
            headers=reporting_actors.reporter.headers,
            files={"file": ("image.png", image_bytes(), "image/png")},
            data=data,
        )
        assert response.status_code == 422
    assert not auth_db.settings.media_storage_path.exists()


async def test_http_file_limit_and_archive(
    client: AsyncClient, auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    auth_db.settings = auth_db.settings.model_copy(update={"media_max_bytes": 1024})
    too_large = await client.post(
        "/api/v1/media",
        headers=actors.reporter.headers,
        files={"file": ("image.png", image_bytes() + b"x" * 2048, "image/png")},
        data={"title": "Titre", "credit": "Credit", "license": "Droits"},
    )
    assert too_large.status_code == 413 and not auth_db.settings.media_storage_path.exists()
    asset = await upload_image(auth_db, actors)
    path = f"/api/v1/media/{asset.id}"
    assert (
        await client.post(
            path + "/archive",
            headers=actors.editor.headers,
            json={"expected_version": 1, "reason": "Archive"},
        )
    ).status_code == 403
    archived = await client.post(
        path + "/archive",
        headers=actors.admin.headers,
        json={"expected_version": 1, "reason": "Droits expires"},
    )
    assert archived.status_code == 200 and archived.json()["status"] == "archived"
    assert (await client.get("/api/v1/media", headers=actors.editor.headers)).json() == []
    assert (
        len(
            (
                await client.get(
                    "/api/v1/media?include_archived=true", headers=actors.editor.headers
                )
            ).json()
        )
        == 1
    )
    assert (await client.get(path + "/preview", headers=actors.editor.headers)).status_code == 200


async def test_shared_image_remains_public_until_last_article_is_withdrawn(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    asset = await upload_image(auth_db, actors)
    articles = []
    for slug in ("premier", "second"):
        article = await publication(auth_db, actors, slug)
        async with auth_db.service() as auth:
            article = await EditorialService(auth).attach_media(
                actors.editor.principal,
                article.id,
                MediaAttach(
                    expected_version=1,
                    media_id=asset.id,
                    language="fr",
                    position=0,
                    alt_text="Photo",
                ),
            )
        articles.append(await publish_article(auth_db, actors, article))
    for index, article in enumerate(articles):
        async with auth_db.service() as auth:
            await EditorialService(auth).withdraw(
                actors.super_admin.principal,
                article.id,
                PublicationAction(expected_version=article.version, reason="Retrait"),
            )
        async with auth_db.factory() as session:
            public = PublicMediaService(session, auth_db.settings)
            if index == 0:
                assert (await public.content(asset.id))[1] == "image/png"
            else:
                from souplas.domains.media.errors import MediaNotFound

                with pytest.raises(MediaNotFound):
                    await public.content(asset.id)


@pytest.mark.parametrize(
    "suffix,body",
    [
        ("", {"media_id": str(uuid.uuid4()), "language": "fr", "position": 0, "alt_text": "Image"}),
        ("/fr/" + str(uuid.uuid4()), {"expected_version": 1, "position": 0, "alt_text": " "}),
        (
            "",
            {
                "expected_version": 1,
                "media_id": str(uuid.uuid4()),
                "language": "es",
                "position": 0,
                "alt_text": "Image",
            },
        ),
        (
            "",
            {
                "expected_version": 1,
                "media_id": str(uuid.uuid4()),
                "language": "fr",
                "position": 20,
                "alt_text": "Image",
            },
        ),
    ],
)
async def test_http_placements_validate_language_position_and_alt(
    client: AsyncClient, reporting_actors: ReportingActors, suffix: str, body: dict
) -> None:
    path = f"/api/v1/editorial/publications/{uuid.uuid4()}/media" + suffix
    response = await client.request(
        "PUT" if suffix else "POST", path, headers=reporting_actors.editor.headers, json=body
    )
    assert response.status_code == 422


@pytest.mark.parametrize("streamed", [False, True])
async def test_upload_body_limit_before_multipart_parsing(streamed: bool) -> None:
    called = False

    async def inner(scope: Scope, receive: Receive, send: Send) -> None:
        nonlocal called
        called = True
        await Response(b"accepted")(scope, receive, send)

    app = MediaUploadLimitMiddleware(inner, path="/api/v1/media", max_bytes=1024)

    async def chunks():
        yield b"x" * 40000
        yield b"x" * 40000

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.post("/api/v1/media", content=chunks() if streamed else b"x" * 80000)
        assert response.status_code == 413 and response.headers["cache-control"] == "no-store"
        assert not called
        accepted = await http.post("/api/v1/media", content=b"small")
        assert accepted.status_code == 200 and called


async def test_oversized_request_keeps_cors_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    configured = get_settings().model_copy(
        update={"media_max_bytes": 1024, "cors_origins": [AnyHttpUrl("http://localhost:3000")]}
    )
    monkeypatch.setattr("souplas.main.get_settings", lambda: configured)
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.post(
            "/api/v1/media", content=b"x" * 80000, headers={"Origin": "http://localhost:3000"}
        )
        assert response.status_code == 413
        assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
