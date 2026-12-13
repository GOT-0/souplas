import json
import uuid
from datetime import datetime, timedelta

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, text, update
from sqlalchemy.exc import DBAPIError

from conftest import AuthDatabase, ReportingActors
from souplas.domains.auth.security import utcnow
from souplas.domains.editorial.errors import EditorialError, EditorialVersionConflict
from souplas.domains.editorial.public import PublicPublicationService
from souplas.domains.editorial.service import EditorialService
from souplas.domains.identity.rbac import PermissionDenied
from souplas.models.editorial import LiveTranslation
from souplas.models.identity import UserProfile
from souplas.schemas.editorial import (
    PublicationAction,
    PublicationCreate,
    PublicationRestore,
    PublicationReview,
    SignatureUpdate,
)
from test_editorial import publication


async def test_signature_is_versioned_scoped_and_counts_as_a_contribution(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    a = reporting_actors
    await auth_db.connection.execute(
        update(UserProfile)
        .where(UserProfile.user_id == a.editor.principal.user_id)
        .values(display_name="Rédacteur distinct")
    )
    article = await publication(auth_db, a)
    assert article.signature == "Reporting test"
    assert article.editor_display_name == "Rédacteur distinct"
    assert article.reporter_display_name == "Reporting test"
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        change = SignatureUpdate(
            expected_version=article.version,
            signature="Rédaction SouPlas",
            reason="Signature collective",
        )
        with pytest.raises(PermissionDenied):
            await service.update_signature(a.reporter.principal, article.id, change)
        article = await service.update_signature(a.admin.principal, article.id, change)
        with pytest.raises(EditorialVersionConflict):
            await service.update_signature(a.editor.principal, article.id, change)
        unchanged = await service.update_signature(
            a.admin.principal,
            article.id,
            change.model_copy(update={"expected_version": article.version}),
        )
        assert unchanged.version == article.version
        events = await service.events(a.editor.principal, article.id, 20, 0)
        assert events[-1].action == "publication.signature_updated"
        assert events[-1].details["previous_signature"] == "Reporting test"
        article = await service.submit(a.editor.principal, article.id, article.version)
        with pytest.raises(PermissionDenied):
            await service.review(
                a.admin.principal,
                article.id,
                PublicationReview(expected_version=article.version, decision="approve"),
            )
        article = await service.review(
            a.super_admin.principal,
            article.id,
            PublicationReview(expected_version=article.version, decision="approve"),
        )
        with pytest.raises(EditorialError):
            await service.update_signature(
                a.admin.principal,
                article.id,
                SignatureUpdate(
                    expected_version=article.version, signature="Autre signature", reason="Essai"
                ),
            )


async def test_signature_and_public_dates_survive_profile_changes_withdrawal_and_republication(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    a = reporting_actors
    article = await publication(auth_db, a)
    current = [utcnow()]
    first = current[0]
    async with auth_db.service() as auth:
        auth.clock = lambda: current[0]
        service = EditorialService(auth)

        async def release():
            nonlocal article
            article = await service.submit(a.editor.principal, article.id, article.version)
            article = await service.review(
                a.admin.principal,
                article.id,
                PublicationReview(expected_version=article.version, decision="approve"),
            )
            article = await service.publish(a.super_admin.principal, article.id, article.version)

        await release()
        assert article.first_published_at == first
        assert article.translation_workflows[0].public_updated_at is None
        current[0] += timedelta(seconds=2)
        article = await service.reopen(
            a.editor.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Republication identique"),
        )
        await release()
        assert article.translation_workflows[0].public_updated_at is None
        current[0] += timedelta(seconds=2)
        article = await service.reopen(
            a.editor.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Nouvelle signature"),
        )
        article = await service.update_signature(
            a.editor.principal,
            article.id,
            SignatureUpdate(
                expected_version=article.version,
                signature="Collectif SouPlas",
                reason="Choix éditorial",
            ),
        )
        await release()
        updated = current[0]
        assert article.translation_workflows[0].public_updated_at == updated
        current[0] += timedelta(seconds=2)
        article = await service.withdraw(
            a.super_admin.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Essai archive"),
        )
        assert article.first_published_at == first
        assert article.translation_workflows[0].public_updated_at == updated
        article = await service.reopen(
            a.editor.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Remise en ligne identique"),
        )
        await release()
        assert article.translation_workflows[0].first_published_at == first
        assert article.translation_workflows[0].public_updated_at == updated
    await auth_db.connection.execute(update(UserProfile).values(display_name="Profil renommé"))
    async with auth_db.factory() as session:
        public = PublicPublicationService(session)
        detail = await public.get("fr", "acces-eau")
        assert detail.author_display_name == "Collectif SouPlas"
        assert detail.published_at == first and detail.public_updated_at == updated
        cards = await public.search_publications("fr", 20, 0, "Collectif SouPlas")
        assert cards.total == 1 and cards.items[0].author_display_name == detail.author_display_name
        assert (await public.homepage("fr"))[0].author_display_name == detail.author_display_name
    with pytest.raises(DBAPIError, match="approved immutable translation"):
        async with auth_db.connection.begin_nested():
            await auth_db.connection.execute(
                update(LiveTranslation)
                .where(LiveTranslation.publication_id == article.id)
                .values(signature="Sans validation")
            )


async def test_direct_signature_defaults_to_editor_and_old_snapshots_remain_restorable(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    a = reporting_actors
    await auth_db.connection.execute(
        update(UserProfile)
        .where(UserProfile.user_id == a.editor.principal.user_id)
        .values(display_name="Rédacteur Exemple")
    )
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.create(
            a.editor.principal, PublicationCreate(language="fr", title="Article direct")
        )
        assert article.signature == "Rédacteur Exemple"
        assert article.reporter_display_name is None
        changed = await service.update_signature(
            a.editor.principal,
            article.id,
            SignatureUpdate(expected_version=1, signature="Collectif", reason="Signature publique"),
        )
        restored = await service.restore(
            a.editor.principal,
            article.id,
            PublicationRestore(
                expected_version=changed.version,
                revision_version=1,
                reason="Retour à la signature initiale",
            ),
        )
        assert restored.signature == "Rédacteur Exemple"


async def test_migration_recovers_language_dates_without_publishing_or_guessing_signatures(
    auth_db: AuthDatabase,
) -> None:
    def check(connection: Connection) -> None:
        previous_path = connection.scalar(text("SHOW search_path"))
        schema = "signature_legacy_" + uuid.uuid4().hex
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        connection.execute(text(f'SET LOCAL search_path TO "{schema}", public'))
        config = Config("alembic.ini")
        config.attributes.update(connection=connection, version_table_schema=schema)
        command.upgrade(config, "0027_language_media_release")
        actor = uuid.uuid4()
        connection.execute(
            text("INSERT INTO users(id,email) VALUES (:id,:email)"),
            {"id": actor, "email": "legacy@example.test"},
        )
        ids = [uuid.uuid4() for _ in range(3)]
        for index, publication_id in enumerate(ids):
            connection.execute(
                text(
                    "INSERT INTO "
                    "editorial_publications(id,created_by,original_language,status,version) "
                    "VALUES (:id,:actor,'fr',:status,5)"
                ),
                dict(id=publication_id, actor=actor, status="withdrawn" if index == 1 else "draft"),
            )
            if index == 2:
                continue
            for version in (1, 2, 3, 4):
                snapshot = {
                    "status": "approved",
                    "translations": [
                        dict(
                            language=lang,
                            slug=f"{lang}-{index}",
                            title="Titre",
                            excerpt="Résumé",
                            body="Correction" if lang == "fr" and version >= 3 else "Original",
                        )
                        for lang in ("fr", "en")
                    ],
                    "media": [],
                }
                connection.execute(
                    text(
                        "INSERT INTO "
                        "editorial_revisions(id,publication_id,version,actor_id,snapshot) "
                        "VALUES (:id,:publication,:version,:actor,CAST(:snapshot AS jsonb))"
                    ),
                    dict(
                        id=uuid.uuid4(),
                        publication=publication_id,
                        version=version,
                        actor=actor,
                        snapshot=json.dumps(snapshot),
                    ),
                )
                action = "publication.approved" if version % 2 else "publication.published"
                details = {} if version % 2 else {"approved_version": version - 1}
                connection.execute(
                    text(
                        "INSERT INTO "
                        "editorial_events(id,publication_id,version,actor_id,action,details,"
                        "occurred_at) VALUES (:id,:publication,:version,:actor,:action,"
                        "CAST(:details AS jsonb),CAST(:at AS timestamptz))"
                    ),
                    dict(
                        id=uuid.uuid4(),
                        publication=publication_id,
                        version=version,
                        actor=actor,
                        action=action,
                        details=json.dumps(details),
                        at=datetime.fromisoformat(f"2026-01-0{version}T12:00:00+00:00"),
                    ),
                )
            for lang in ("fr", "en"):
                connection.execute(
                    text(
                        "INSERT INTO "
                        "editorial_translation_workflows(publication_id,language,status,"
                        "approved_version,published_version,published_at) VALUES (:id,:lang,"
                        ":status,3,:live,CAST(:at AS timestamptz))"
                    ),
                    dict(
                        id=publication_id,
                        lang=lang,
                        status="withdrawn" if index else "draft",
                        live=None if index else 3,
                        at=None if index else datetime.fromisoformat("2026-01-04T12:00:00+00:00"),
                    ),
                )
                if index == 0:
                    connection.execute(
                        text(
                            "INSERT INTO "
                            "editorial_live_translations(id,publication_id,version,language,"
                            "slug,title,excerpt,body) VALUES (:id,:publication,3,:lang,:slug,"
                            "'Titre','Résumé',:body)"
                        ),
                        dict(
                            id=uuid.uuid4(),
                            publication=publication_id,
                            lang=lang,
                            slug=f"{lang}-{index}",
                            body="Correction" if lang == "fr" else "Original",
                        ),
                    )
            if index == 0:
                connection.execute(
                    text(
                        "UPDATE editorial_publications SET "
                        "published_version=3,published_at='2026-01-04T12:00:00Z' WHERE id=:id"
                    ),
                    dict(id=publication_id),
                )
        before = connection.execute(
            text(
                "SELECT publication_id,language,slug,body FROM editorial_live_translations "
                "ORDER BY language"
            )
        ).all()
        command.upgrade(config, "head")
        after = connection.execute(
            text(
                "SELECT publication_id,language,slug,body FROM editorial_live_translations "
                "ORDER BY language"
            )
        ).all()
        assert after == before and len(after) == 2
        assert (
            connection.scalar(
                text("SELECT count(*) FROM editorial_live_translations WHERE signature IS NOT NULL")
            )
            == 0
        )
        rows = connection.execute(
            text(
                "SELECT language,first_published_at,public_updated_at FROM "
                "editorial_translation_workflows WHERE publication_id=:id ORDER BY language"
            ),
            dict(id=ids[0]),
        ).all()
        assert [
            (
                r.language,
                r.first_published_at.day,
                r.public_updated_at.day if r.public_updated_at else None,
            )
            for r in rows
        ] == [("en", 2, None), ("fr", 2, 4)]
        assert (
            connection.scalar(
                text("SELECT first_published_at FROM editorial_publications WHERE id=:id"),
                dict(id=ids[2]),
            )
            is None
        )
        assert (
            connection.scalar(
                text("SELECT status FROM editorial_publications WHERE id=:id"), dict(id=ids[1])
            )
            == "withdrawn"
        )
        connection.execute(text("SET LOCAL search_path TO " + previous_path))

    await auth_db.connection.run_sync(check)
