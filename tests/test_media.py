import hashlib
import io
import uuid
from pathlib import Path

import pytest
from PIL import Image, PngImagePlugin
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError
from starlette.datastructures import UploadFile

from conftest import AuthDatabase, ReportingActors
from souplas.core.config import Settings
from souplas.domains.auth.errors import AuthError
from souplas.domains.editorial.errors import (
    EditorialError,
    EditorialNotFound,
    EditorialVersionConflict,
)
from souplas.domains.editorial.public import PublicPublicationService
from souplas.domains.editorial.service import EditorialService
from souplas.domains.identity.rbac import PermissionDenied
from souplas.domains.media.errors import (
    MediaError,
    MediaInvalid,
    MediaNotFound,
    MediaTooLarge,
    MediaUnavailable,
)
from souplas.domains.media.service import MediaService, PublicMediaService
from souplas.domains.media.storage import LocalMediaStorage, prepare_image
from souplas.models.auth import AuthSession
from souplas.models.editorial import Publication, PublicationEvent, PublicationRevision
from souplas.models.identity import Permission, Role, RolePermission
from souplas.models.media import LiveMedia, MediaAsset, MediaEvent, PublicationMedia
from souplas.schemas.editorial import (
    PublicationAction,
    PublicationCreate,
    PublicationRestore,
    PublicationReview,
    TranslationAssignment,
    TranslationCreate,
    TranslationReview,
)
from souplas.schemas.media import MediaAttach, MediaMetadata, MediaPlacement, MediaResponse
from test_editorial import accepted_report, publication


def image_bytes(image_format: str = "PNG") -> bytes:
    with Image.new("RGB", (20, 10), "blue") as image:
        output = io.BytesIO()
        image.save(output, format=image_format)
        return output.getvalue()


def settings(**overrides) -> Settings:
    return Settings(
        _env_file=None, database_url="postgresql+asyncpg://test@localhost/test", **overrides
    )


@pytest.mark.parametrize(
    "image_format,content_type",
    [("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp")],
)
def test_supported_images_are_decoded_and_reencoded(image_format: str, content_type: str) -> None:
    prepared = prepare_image(image_bytes(image_format), settings())
    assert prepared.content_type == content_type and (prepared.width, prepared.height) == (20, 10)
    assert prepared.sha256 == hashlib.sha256(prepared.data).hexdigest()
    with Image.open(io.BytesIO(prepared.data)) as image:
        image.load()
        assert image.info.get("exif") is None


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"<svg></svg>",
        b"<html>file</html>",
        b"%PDF",
        b"MZ executable",
        b"\x89PNG\r\n\x1a\n",
        image_bytes("GIF"),
    ],
)
def test_invalid_files_are_rejected(payload: bytes) -> None:
    with pytest.raises(MediaInvalid):
        prepare_image(payload, settings())


def test_orientation_is_applied_and_private_metadata_stripped() -> None:
    with Image.new("RGB", (20, 10), "red") as image:
        exif = image.getexif()
        exif[274] = 6
        exif[315] = "Private author"
        output = io.BytesIO()
        image.save(output, format="JPEG", exif=exif)
        result = prepare_image(output.getvalue(), settings())
    assert (result.width, result.height) == (10, 20)
    with Image.open(io.BytesIO(result.data)) as clean:
        assert not clean.getexif()
    with Image.new("RGB", (20, 10)) as image:
        info = PngImagePlugin.PngInfo()
        info.add_text("Private location", "Private location data")
        output = io.BytesIO()
        image.save(output, format="PNG", pnginfo=info)
        result = prepare_image(output.getvalue(), settings())
    with Image.open(io.BytesIO(result.data)) as clean:
        assert "Private location" not in clean.info


def test_image_limits_and_animation_are_rejected() -> None:
    with pytest.raises(MediaTooLarge):
        prepare_image(image_bytes() + b"x" * 2048, settings(media_max_bytes=1024))
    with pytest.raises(MediaTooLarge):
        prepare_image(image_bytes(), settings(media_max_pixels=100))
    with Image.new("RGB", (20, 10), "red") as first, Image.new("RGB", (20, 10), "blue") as second:
        output = io.BytesIO()
        first.save(output, format="PNG", save_all=True, append_images=[second])
        with pytest.raises(MediaInvalid):
            prepare_image(output.getvalue(), settings())


@pytest.mark.parametrize(
    "key",
    ["../outside.png", "C:/outside.png", "filename.png", "0" * 32 + ".html", "0" * 32 + ".PNG"],
)
def test_storage_rejects_paths_and_untrusted_names(tmp_path: Path, key: str) -> None:
    with pytest.raises(MediaUnavailable):
        LocalMediaStorage(tmp_path).path(key)


def test_storage_detects_missing_or_altered_files(tmp_path: Path) -> None:
    storage = LocalMediaStorage(tmp_path)
    key = f"{uuid.uuid4().hex}.png"
    data = image_bytes()
    digest = hashlib.sha256(data).hexdigest()
    with pytest.raises(MediaUnavailable):
        storage.read(key, digest, len(data))
    storage.write(key, data)
    assert storage.read(key, digest, len(data)) == data
    with pytest.raises(MediaUnavailable):
        storage.write(key, b"replacement")
    storage.path(key).write_bytes(b"altered")
    with pytest.raises(MediaUnavailable):
        storage.read(key, digest, len(data))


async def upload_image(
    db: AuthDatabase, actors: ReportingActors, actor: str = "reporter"
) -> MediaResponse:
    file = UploadFile(io.BytesIO(image_bytes()), filename="../../untrusted-name.png")
    try:
        async with db.service() as auth:
            return await MediaService(auth).upload(
                getattr(actors, actor).principal,
                file,
                MediaMetadata(
                    title="Photo de terrain",
                    credit="Equipe SouPlas",
                    license="Autorisation obtenue",
                ),
            )
    finally:
        await file.close()


async def attached_article(db: AuthDatabase, actors: ReportingActors):
    asset = await upload_image(db, actors)
    article = await publication(db, actors)
    async with db.service() as auth:
        article = await EditorialService(auth).attach_media(
            actors.editor.principal,
            article.id,
            MediaAttach(
                expected_version=1,
                media_id=asset.id,
                language="fr",
                position=0,
                is_cover=True,
                alt_text="Point d'eau",
                caption="Photographie de terrain",
            ),
        )
    return article, asset


async def test_create_with_cover_is_atomic_and_records_one_revision(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    report = await accepted_report(auth_db, actors)
    asset = await upload_image(auth_db, actors)
    payload = dict(
        source_report_id=report.id,
        language="fr",
        slug="article-illustre",
        title="Article illustré",
        excerpt="Résumé",
        body="Texte de l'article",
        public_references="Fiction : travail original pour le test.",
        geographic_scope="national",
        category="culture",
    )
    async with auth_db.service() as auth:
        article = await EditorialService(auth).create(
            actors.editor.principal,
            PublicationCreate(
                **payload,
                cover_media={
                    "media_id": asset.id,
                    "alt_text": "Photo de terrain",
                    "caption": "Vue du quartier",
                },
            ),
        )
    assert article.version == 1
    assert len(article.media) == 1
    assert article.media[0].media_id == asset.id
    assert article.media[0].is_cover
    assert article.media[0].language == "fr"
    assert (
        await auth_db.connection.scalar(
            select(PublicationRevision.snapshot).where(
                PublicationRevision.publication_id == article.id
            )
        )
        is not None
    )
    assert (
        await auth_db.connection.scalar(
            select(PublicationEvent.action).where(PublicationEvent.publication_id == article.id)
        )
        == "publication.created"
    )
    assert (
        await auth_db.connection.scalar(
            select(PublicationMedia.media_id).where(PublicationMedia.publication_id == article.id)
        )
        == asset.id
    )
    published = await publish_article(auth_db, actors, article)
    assert published.status == "published" and published.published_version == 3
    assert (
        await auth_db.connection.scalar(
            select(LiveMedia.media_id).where(LiveMedia.publication_id == article.id)
        )
        == asset.id
    )
    async with auth_db.factory() as session:
        public = await PublicPublicationService(session).get("fr", "article-illustre")
    assert public.media[0].alt_text == "Photo de terrain"

    second_report = await accepted_report(auth_db, actors)
    second_payload = {**payload, "source_report_id": second_report.id, "slug": "article-sans-image"}
    with pytest.raises(MediaNotFound):
        async with auth_db.service() as auth:
            await EditorialService(auth).create(
                actors.editor.principal,
                PublicationCreate(
                    **second_payload,
                    cover_media={"media_id": uuid.uuid4(), "alt_text": "Image absente"},
                ),
            )
    assert (
        await auth_db.connection.scalar(
            select(Publication.id).where(Publication.source_report_id == second_report.id)
        )
        is None
    )
    async with auth_db.service() as auth:
        retry = await EditorialService(auth).create(
            actors.editor.principal, PublicationCreate(**second_payload)
        )
    assert retry.version == 1 and retry.media == []


async def publish_article(db: AuthDatabase, actors: ReportingActors, article):
    async with db.service() as auth:
        service = EditorialService(auth)
        article = await service.submit(actors.editor.principal, article.id, article.version)
        article = await service.review(
            actors.admin.principal,
            article.id,
            PublicationReview(expected_version=article.version, decision="approve"),
        )
        return await service.publish(actors.super_admin.principal, article.id, article.version)


async def test_private_library_ownership_and_editor_read_all(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    asset = await upload_image(auth_db, actors)
    assert "storage_key" not in asset.model_dump()
    async with auth_db.service() as auth:
        media = MediaService(auth)
        assert (await media.get(actors.reporter.principal, asset.id)).id == asset.id
        with pytest.raises(MediaNotFound):
            await media.get(actors.other.principal, asset.id)
        assert await media.list_assets(actors.other.principal, False, 20, 0) == []
        assert len(await media.list_assets(actors.editor.principal, False, 20, 0)) == 1
        assert (await media.preview(actors.reporter.principal, asset.id))[1] == "image/png"
        with pytest.raises(PermissionDenied):
            await media.get(actors.reader.principal, asset.id)
    async with auth_db.factory() as session:
        with pytest.raises(MediaNotFound):
            await PublicMediaService(session, auth_db.settings).content(asset.id)
    assert len(list(auth_db.settings.media_storage_path.iterdir())) == 1
    assert await auth_db.connection.scalar(select(MediaEvent.action)) == "media.uploaded"


async def test_explicit_read_all_permission_without_read_own(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    asset = await upload_image(auth_db, reporting_actors)
    role_id = await auth_db.connection.scalar(select(Role.id).where(Role.code == "reader"))
    permission_id = await auth_db.connection.scalar(
        select(Permission.id).where(Permission.code == "media.read_all")
    )
    await auth_db.connection.execute(
        RolePermission.__table__.insert().values(role_id=role_id, permission_id=permission_id)
    )
    async with auth_db.service() as auth:
        media = MediaService(auth)
        assert (await media.get(reporting_actors.reader.principal, asset.id)).id == asset.id
        assert len(await media.list_assets(reporting_actors.reader.principal, False, 20, 0)) == 1


@pytest.mark.parametrize("failure", ["permission", "revoked"])
async def test_upload_authentication_checked_before_file_processing(
    auth_db: AuthDatabase, reporting_actors: ReportingActors, failure: str
) -> None:
    actors = reporting_actors
    actor = actors.reader if failure == "permission" else actors.reporter
    expected = PermissionDenied
    if failure == "revoked":
        from souplas.domains.auth.security import utcnow

        await auth_db.connection.execute(
            update(AuthSession)
            .where(AuthSession.id == actor.principal.session_id)
            .values(revoked_at=utcnow())
        )
        expected = AuthError
    file = UploadFile(io.BytesIO(b"invalid"))
    async with auth_db.service() as auth:
        with pytest.raises(expected):
            await MediaService(auth).upload(
                actor.principal,
                file,
                MediaMetadata(title="Titre", credit="Credit", license="Droits"),
            )
    assert file.file.tell() == 0
    await file.close()
    assert not auth_db.settings.media_storage_path.exists()


async def test_database_failure_removes_only_new_upload_file(
    auth_db: AuthDatabase, reporting_actors: ReportingActors, monkeypatch: pytest.MonkeyPatch
) -> None:
    asset = await upload_image(auth_db, reporting_actors)
    files = set(auth_db.settings.media_storage_path.iterdir())
    async with auth_db.service() as auth:
        original_flush = auth.session.flush

        async def fail():
            await original_flush()
            raise RuntimeError("Simulated media failure")

        monkeypatch.setattr(auth.session, "flush", fail)
        file = UploadFile(io.BytesIO(image_bytes()))
        with pytest.raises(RuntimeError, match="media failure"):
            await MediaService(auth).upload(
                reporting_actors.reporter.principal,
                file,
                MediaMetadata(title="Titre", credit="Credit", license="Droits"),
            )
        await file.close()
    assert set(auth_db.settings.media_storage_path.iterdir()) == files
    assert list(await auth_db.connection.scalars(select(MediaAsset.id))) == [asset.id]


async def test_attachments_are_versioned_and_keep_public_caption_until_republication(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article, asset = await attached_article(auth_db, actors)
    assert article.version == 2 and article.media[0].credit == "Equipe SouPlas"
    article = await publish_article(auth_db, actors, article)
    assert article.version == 5
    async with auth_db.factory() as session:
        public = await PublicPublicationService(session).get("fr", "acces-eau")
        assert public.media[0].caption == "Photographie de terrain"
        assert public.media[0].url == f"/api/v1/media/{asset.id}/content"
        assert (
            "uploaded_by" not in public.model_dump_json()
            and "storage_key" not in public.model_dump_json()
        )
        assert (await PublicMediaService(session, auth_db.settings).content(asset.id))[
            1
        ] == "image/png"
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        with pytest.raises(EditorialError):
            await service.update_media(
                actors.editor.principal,
                article.id,
                "fr",
                asset.id,
                MediaPlacement(expected_version=5, position=0, alt_text="Nouveau texte"),
            )
        article = await service.reopen(
            actors.editor.principal,
            article.id,
            PublicationAction(expected_version=5, reason="Corriger la legende"),
        )
        article = await service.update_media(
            actors.editor.principal,
            article.id,
            "fr",
            asset.id,
            MediaPlacement(
                expected_version=6,
                position=0,
                is_cover=True,
                alt_text="Point d'eau",
                caption="Legende corrigee",
            ),
        )
    async with auth_db.factory() as session:
        assert (await PublicPublicationService(session).get("fr", "acces-eau")).media[
            0
        ].caption == "Photographie de terrain"
    article = await publish_article(auth_db, actors, article)
    async with auth_db.factory() as session:
        assert (await PublicPublicationService(session).get("fr", "acces-eau")).media[
            0
        ].caption == "Legende corrigee"
    async with auth_db.service() as auth:
        await EditorialService(auth).withdraw(
            actors.super_admin.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Retrait"),
        )
    async with auth_db.factory() as session:
        with pytest.raises(MediaNotFound):
            await PublicMediaService(session, auth_db.settings).content(asset.id)


async def test_attachment_conflicts_versions_and_language_are_atomic(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article, asset = await attached_article(auth_db, actors)
    second = await upload_image(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        with pytest.raises(EditorialVersionConflict):
            await service.attach_media(
                actors.editor.principal,
                article.id,
                MediaAttach(
                    expected_version=1,
                    media_id=second.id,
                    language="fr",
                    position=1,
                    alt_text="Image",
                ),
            )
        with pytest.raises(EditorialNotFound):
            await service.attach_media(
                actors.editor.principal,
                article.id,
                MediaAttach(
                    expected_version=2,
                    media_id=second.id,
                    language="ht",
                    position=1,
                    alt_text="Image",
                ),
            )
        for position, cover in ((0, False), (1, True)):
            with pytest.raises(MediaError):
                await service.attach_media(
                    actors.editor.principal,
                    article.id,
                    MediaAttach(
                        expected_version=2,
                        media_id=second.id,
                        language="fr",
                        position=position,
                        is_cover=cover,
                        alt_text="Image",
                    ),
                )
        current = await service.get(actors.editor.principal, article.id)
        assert current.version == 2 and len(current.media) == 1
        with pytest.raises(PermissionDenied):
            await service.detach_media(
                actors.reporter.principal,
                article.id,
                "fr",
                asset.id,
                PublicationAction(expected_version=2, reason="Retirer"),
            )


async def test_detach_and_restore_keep_media_history_and_files(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article, asset = await attached_article(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.detach_media(
            actors.editor.principal,
            article.id,
            "fr",
            asset.id,
            PublicationAction(expected_version=2, reason="Retirer l'image"),
        )
        assert article.media == []
        article = await service.restore(
            actors.editor.principal,
            article.id,
            PublicationRestore(expected_version=3, revision_version=2, reason="Restaurer l'image"),
        )
        assert article.media[0].media_id == asset.id
        article = await service.restore(
            actors.editor.principal,
            article.id,
            PublicationRestore(
                expected_version=4, revision_version=1, reason="Ancienne revision sans image"
            ),
        )
        assert article.media == []
        assert (await service.revision(actors.editor.principal, article.id, 2)).snapshot["media"][
            0
        ]["media_id"] == str(asset.id)
    assert len(list(auth_db.settings.media_storage_path.iterdir())) == 1


async def test_archive_preserves_file_and_blocks_restore_of_archived_media(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article, asset = await attached_article(auth_db, actors)
    async with auth_db.service() as auth:
        media = MediaService(auth)
        with pytest.raises(PermissionDenied):
            await media.archive(
                actors.editor.principal,
                asset.id,
                PublicationAction(expected_version=1, reason="Archivage"),
            )
        with pytest.raises(MediaError):
            await media.archive(
                actors.admin.principal,
                asset.id,
                PublicationAction(expected_version=1, reason="Archivage"),
            )
        service = EditorialService(auth)
        await service.detach_media(
            actors.editor.principal,
            article.id,
            "fr",
            asset.id,
            PublicationAction(expected_version=2, reason="Retirer"),
        )
        archived = await media.archive(
            actors.admin.principal,
            asset.id,
            PublicationAction(expected_version=1, reason="Droits expires"),
        )
        assert archived.status == "archived" and archived.version == 2
        assert await media.list_assets(actors.editor.principal, False, 20, 0) == []
        assert len(await media.list_assets(actors.editor.principal, True, 20, 0)) == 1
        assert (await media.preview(actors.editor.principal, asset.id))[1] == "image/png"
        with pytest.raises(MediaError):
            await service.restore(
                actors.editor.principal,
                article.id,
                PublicationRestore(expected_version=3, revision_version=2, reason="Retour"),
            )
        assert (await service.get(actors.editor.principal, article.id)).version == 3
    assert len(list(auth_db.settings.media_storage_path.iterdir())) == 1
    events = list(await auth_db.connection.scalars(select(MediaEvent).order_by(MediaEvent.version)))
    assert len(events) == 2


async def test_live_references_block_archive_even_after_draft_detachment(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article, asset = await attached_article(auth_db, actors)
    article = await publish_article(auth_db, actors, article)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        await service.reopen(
            actors.editor.principal,
            article.id,
            PublicationAction(expected_version=5, reason="Retirer l'image"),
        )
        await service.detach_media(
            actors.editor.principal,
            article.id,
            "fr",
            asset.id,
            PublicationAction(expected_version=6, reason="Retirer"),
        )
        with pytest.raises(MediaError):
            await MediaService(auth).archive(
                actors.admin.principal,
                asset.id,
                PublicationAction(expected_version=1, reason="Archive"),
            )


async def test_media_contributor_cannot_review_own_changes(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article, asset = await attached_article(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        await service.update_media(
            actors.admin.principal,
            article.id,
            "fr",
            asset.id,
            MediaPlacement(expected_version=2, position=0, alt_text="Correction"),
        )
        await service.submit(actors.editor.principal, article.id, 3)
        with pytest.raises(PermissionDenied):
            await service.review(
                actors.admin.principal,
                article.id,
                PublicationReview(expected_version=4, decision="approve"),
            )


async def test_database_guards_keep_content_and_history_immutable(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    article, asset = await attached_article(auth_db, reporting_actors)
    for statement in (
        update(MediaAsset).where(MediaAsset.id == asset.id).values(credit="Changed"),
        delete(MediaAsset).where(MediaAsset.id == asset.id),
        delete(MediaEvent).where(MediaEvent.media_id == asset.id),
        update(MediaAsset).where(MediaAsset.id == asset.id).values(status="archived", version=2),
    ):
        with pytest.raises(DBAPIError):
            async with auth_db.connection.begin_nested():
                await auth_db.connection.execute(statement)
    article = await publish_article(auth_db, reporting_actors, article)
    with pytest.raises(DBAPIError, match="approved revision"):
        async with auth_db.connection.begin_nested():
            await auth_db.connection.execute(
                update(LiveMedia).where(LiveMedia.media_id == asset.id).values(caption="Unapproved")
            )


async def test_language_specific_captions_and_live_language_restore_guard(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article, asset = await attached_article(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        await service.add_translation(
            actors.editor.principal,
            article.id,
            TranslationCreate(
                expected_version=2,
                language="ht",
                slug="akse-dlo",
                title="Akse ak dlo",
                excerpt="Anket",
                body="Atik",
                public_references="Fiction : travail original pour le test.",
            ),
        )
        article = await service.attach_media(
            actors.editor.principal,
            article.id,
            MediaAttach(
                expected_version=3,
                media_id=asset.id,
                language="ht",
                position=0,
                is_cover=True,
                alt_text="Pwen dlo",
                caption="Foto nan teren",
            ),
        )
    article = await publish_article(auth_db, actors, article)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.assign_translation(
            actors.admin.principal,
            article.id,
            "ht",
            TranslationAssignment(
                expected_version=article.version,
                assigned_to=actors.editor.principal.user_id,
                source_version=article.published_version,
            ),
        )
        assigned = await service.submit_translation(
            actors.editor.principal, article.id, "ht", article.version
        )
        article = await service.review_translation(
            actors.admin.principal,
            article.id,
            "ht",
            TranslationReview(expected_version=assigned.version, decision="approve"),
        )
        article = await service.publish_translation(
            actors.super_admin.principal, article.id, "ht", article.version
        )
    async with auth_db.factory() as session:
        public = PublicPublicationService(session)
        assert (await public.get("fr", "acces-eau")).media[0].caption == "Photographie de terrain"
        assert (await public.get("ht", "akse-dlo")).media[0].caption == "Foto nan teren"
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.reopen(
            actors.editor.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Retour a une seule langue"),
        )
        with pytest.raises(EditorialError):
            await service.restore(
                actors.editor.principal,
                article.id,
                PublicationRestore(
                    expected_version=article.version,
                    revision_version=2,
                    reason="Version francaise",
                ),
            )
    async with auth_db.factory() as session:
        assert (await PublicPublicationService(session).get("ht", "akse-dlo")).media[
            0
        ].caption == "Foto nan teren"
        assert (await PublicMediaService(session, auth_db.settings).content(asset.id))[
            1
        ] == "image/png"


@pytest.mark.parametrize("operation", ["attach", "update", "detach"])
async def test_attachment_history_failure_rolls_back_content(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    actors = reporting_actors
    if operation == "attach":
        article = await publication(auth_db, actors)
        asset = await upload_image(auth_db, actors)
    else:
        article, asset = await attached_article(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)

        async def fail(*args, **kwargs):
            await auth.session.flush()
            raise RuntimeError("Simulated attachment audit failure")

        monkeypatch.setattr(service, "_record", fail)
        with pytest.raises(RuntimeError, match="audit failure"):
            if operation == "attach":
                await service.attach_media(
                    actors.editor.principal,
                    article.id,
                    MediaAttach(
                        expected_version=article.version,
                        media_id=asset.id,
                        language="fr",
                        position=0,
                        alt_text="Image",
                    ),
                )
            elif operation == "update":
                await service.update_media(
                    actors.editor.principal,
                    article.id,
                    "fr",
                    asset.id,
                    MediaPlacement(
                        expected_version=article.version, position=0, alt_text="Changed"
                    ),
                )
            else:
                await service.detach_media(
                    actors.editor.principal,
                    article.id,
                    "fr",
                    asset.id,
                    PublicationAction(expected_version=article.version, reason="Retrait"),
                )
        current = await service.get(actors.editor.principal, article.id)
        assert current.version == article.version and current.media == article.media
