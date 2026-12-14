import json
import uuid
from datetime import timedelta

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, delete, func, select, update
from sqlalchemy.exc import DBAPIError, IntegrityError

from conftest import AuthDatabase, ReportingActors
from souplas.domains.auth.errors import AuthError
from souplas.domains.auth.security import utcnow
from souplas.domains.editorial.errors import (
    EditorialError,
    EditorialInvalidReport,
    EditorialNotFound,
    EditorialSlugConflict,
    EditorialVersionConflict,
)
from souplas.domains.editorial.service import EditorialService
from souplas.domains.identity.rbac import PermissionDenied
from souplas.domains.reporting.service import ReportingService
from souplas.models.auth import AuthSession
from souplas.models.editorial import (
    Publication,
    PublicationEvent,
    PublicationRevision,
    PublicationTranslation,
)
from souplas.models.identity import Permission, Role, RolePermission, User, UserRole
from souplas.models.reporting import Report, ReportRevision
from souplas.schemas.editorial import (
    PublicationCreate,
    PublicationResponse,
    PublicationRestore,
    TranslationCreate,
    TranslationUpdate,
)
from souplas.schemas.reporting import ReportResponse, ReportReview
from test_reporting import draft_report


async def test_database_guards_direct_origin_and_refuses_destructive_downgrade(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    async with auth_db.service() as auth:
        draft = await EditorialService(auth).create(
            reporting_actors.editor.principal, PublicationCreate(language="ht", title="Pwojè lekòl")
        )
    report = await accepted_report(auth_db, reporting_actors)
    with pytest.raises(DBAPIError, match="origin is immutable"):
        async with auth_db.connection.begin_nested():
            await auth_db.connection.execute(
                update(Publication)
                .where(Publication.id == draft.id)
                .values(source_report_id=report.id, source_report_version=report.version)
            )
    with pytest.raises(IntegrityError, match="source_report_pair"):
        async with auth_db.connection.begin_nested():
            await auth_db.connection.execute(
                Publication.__table__.insert().values(
                    created_by=reporting_actors.editor.principal.user_id,
                    original_language="fr",
                    source_report_version=report.version,
                )
            )

    def downgrade(connection: Connection) -> None:
        migration = ScriptDirectory.from_config(Config("alembic.ini")).get_revision(
            "0021_direct_article_drafts"
        )
        assert migration is not None
        with Operations.context(MigrationContext.configure(connection)):
            migration.module.downgrade()

    with pytest.raises(RuntimeError, match="direct articles"):
        await auth_db.connection.run_sync(downgrade)
    assert await auth_db.connection.scalar(select(Publication.id).where(Publication.id == draft.id))


async def accepted_report(db: AuthDatabase, actors: ReportingActors) -> ReportResponse:
    report = await draft_report(db, actors)
    async with db.service() as auth:
        service = ReportingService(auth)
        report = await service.submit_report(actors.reporter.principal, report.id, report.version)
        return await service.review_report(
            actors.editor.principal,
            report.id,
            ReportReview(
                expected_version=report.version,
                decision="accept",
            ),
        )


async def publication(
    db: AuthDatabase, actors: ReportingActors, slug: str = "acces-eau"
) -> PublicationResponse:
    report = await accepted_report(db, actors)
    async with db.service() as auth:
        return await EditorialService(auth).create(
            actors.editor.principal,
            PublicationCreate(
                source_report_id=report.id,
                language="fr",
                slug=slug,
                title="Acces a l'eau",
                excerpt="Enquete dans la commune",
                body="Article redige",
                public_references="Sc?nario fictif : travail original de la r?daction.",
                geographic_scope="national",
                category="politique",
            ),
        )


async def test_multilingual_publication_and_complete_revision_history(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    assert article.version == 1 and article.status == "draft"
    assert article.source_report_version == 3 and article.languages == ["fr"]
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.add_translation(
            actors.editor.principal,
            article.id,
            TranslationCreate(
                expected_version=1,
                language="ht",
                slug="akse-dlo",
                title="Akse ak dlo",
                excerpt="Anket nan komin nan",
                body="Atik an kreyol",
            ),
        )
        article = await service.add_translation(
            actors.admin.principal,
            article.id,
            TranslationCreate(
                expected_version=2,
                language="en",
                slug="water-access",
                title="Water access",
                excerpt="A local investigation",
                body="Article in English",
            ),
        )
        article = await service.update_translation(
            actors.admin.principal,
            article.id,
            "fr",
            TranslationUpdate(
                expected_version=3,
                slug="acces-eau",
                title="Acces a l'eau corrige",
                excerpt="Enquete precise",
                body="Article avec dates precises",
                reason="Preciser les dates",
            ),
        )
        assert article.version == 4 and article.languages == ["en", "fr", "ht"]
        assert (
            await service.translation(actors.editor.principal, article.id, "ht")
        ).body == "Atik an kreyol"
        french = await service.translation(actors.editor.principal, article.id, "fr")
        assert french.created_by == actors.editor.principal.user_id
        assert french.updated_by == actors.admin.principal.user_id
        history = await service.revisions(actors.editor.principal, article.id, 100, 0)
        assert [revision.version for revision in history] == [1, 2, 3, 4]
        assert history[0].snapshot["translations"][0]["body"] == "Article redige"
        assert len(history[1].snapshot["translations"]) == 2
        assert history[-1].actor_id == actors.admin.principal.user_id
        assert "Notes originales" not in json.dumps([revision.snapshot for revision in history])
        assert "sources" not in article.model_dump()
        events = await service.events(actors.editor.principal, article.id, 100, 0)
        assert [event.action for event in events] == [
            "publication.created",
            "translation.added",
            "translation.added",
            "translation.updated",
        ]
        assert events[-1].details["reason"] == "Preciser les dates"
    assert (
        await auth_db.connection.scalar(
            select(Report.body).where(Report.id == article.source_report_id)
        )
        == "Observations recueillies"
    )


async def test_restoration_creates_new_version_without_erasing_later_translations(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        await service.add_translation(
            actors.editor.principal,
            article.id,
            TranslationCreate(
                expected_version=1,
                language="ht",
                slug="akse-dlo",
                title="Akse ak dlo",
                excerpt="Anket",
                body="Atik",
            ),
        )
        await service.update_translation(
            actors.admin.principal,
            article.id,
            "fr",
            TranslationUpdate(
                expected_version=2,
                slug="nouveau-slug",
                title="Change",
                excerpt="Change",
                body="Change",
            ),
        )
        restored = await service.restore(
            actors.admin.principal,
            article.id,
            PublicationRestore(
                expected_version=3,
                revision_version=1,
                reason="Revenir au texte initial",
            ),
        )
        assert restored.version == 4 and restored.languages == ["fr"]
        assert restored.translations[0].slug == "acces-eau"
        assert restored.translations[0].body == "Article redige"
        assert restored.translations[0].created_by == actors.editor.principal.user_id
        assert restored.translations[0].updated_by == actors.admin.principal.user_id
        assert restored.created_by == article.created_by
        assert restored.source_report_version == article.source_report_version
        assert (await service.revision(actors.editor.principal, article.id, 2)).snapshot[
            "languages"
        ] == ["fr", "ht"]
        assert (await service.revision(actors.editor.principal, article.id, 3)).snapshot[
            "translations"
        ][0]["body"] == "Change"
        events = await service.events(actors.editor.principal, article.id, 100, 0)
        assert events[-1].action == "publication.restored"
        assert events[-1].details == {"restored_version": 1, "reason": "Revenir au texte initial"}
        with pytest.raises(EditorialError):
            await service.restore(
                actors.admin.principal,
                article.id,
                PublicationRestore(
                    expected_version=4,
                    revision_version=4,
                    reason="Identique",
                ),
            )


async def test_only_accepted_report_revision_can_be_used_once(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    report = await draft_report(auth_db, actors)
    data = PublicationCreate(
        source_report_id=report.id,
        language="fr",
        slug="sujet",
        title="Sujet",
        excerpt="Resume",
        body="Article",
    )
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        with pytest.raises(EditorialNotFound):
            await service.create(
                actors.editor.principal, data.model_copy(update={"source_report_id": uuid.uuid4()})
            )
        with pytest.raises(EditorialInvalidReport):
            await service.create(actors.editor.principal, data)
        reporting = ReportingService(auth)
        report = await reporting.submit_report(actors.reporter.principal, report.id, 1)
        with pytest.raises(EditorialInvalidReport):
            await service.create(actors.editor.principal, data)
        report = await reporting.review_report(
            actors.editor.principal,
            report.id,
            ReportReview(
                expected_version=2,
                decision="accept",
            ),
        )
        created = await service.create(actors.editor.principal, data)
        assert created.source_report_version == report.version
        with pytest.raises(EditorialError):
            await service.create(actors.editor.principal, data)
    assert await auth_db.connection.scalar(select(func.count()).select_from(Publication)) == 1
    assert (
        await auth_db.connection.scalar(select(func.count()).select_from(PublicationRevision)) == 1
    )


async def test_slug_uniqueness_and_conflicts_are_atomic_for_create_edit_and_restore(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    first = await publication(auth_db, actors, "initial")
    second_report = await accepted_report(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        await service.add_translation(
            actors.editor.principal,
            first.id,
            TranslationCreate(
                expected_version=1,
                language="ht",
                slug="initial",
                title="Atik",
                excerpt="Anket",
                body="Atik",
            ),
        )
        with pytest.raises(EditorialError):
            await service.add_translation(
                actors.editor.principal,
                first.id,
                TranslationCreate(
                    expected_version=2,
                    language="ht",
                    slug="autre",
                    title="X",
                    excerpt="X",
                    body="X",
                ),
            )
        data = PublicationCreate(
            source_report_id=second_report.id,
            language="fr",
            slug="initial",
            title="Deuxieme",
            excerpt="Resume",
            body="Article",
        )
        with pytest.raises(EditorialSlugConflict):
            await service.create(actors.editor.principal, data)
        await service.update_translation(
            actors.editor.principal,
            first.id,
            "fr",
            TranslationUpdate(
                expected_version=2,
                slug="renomme",
                title="Renomme",
                excerpt="Resume",
                body="Article renomme",
            ),
        )
        second = await service.create(actors.editor.principal, data)
        with pytest.raises(EditorialSlugConflict):
            await service.update_translation(
                actors.editor.principal,
                first.id,
                "fr",
                TranslationUpdate(
                    expected_version=3,
                    slug="initial",
                    title="Ecrasement",
                    excerpt="X",
                    body="X",
                ),
            )
        with pytest.raises(EditorialSlugConflict):
            await service.restore(
                actors.editor.principal,
                first.id,
                PublicationRestore(
                    expected_version=3,
                    revision_version=1,
                    reason="Retour",
                ),
            )
        current = await service.get(actors.editor.principal, first.id)
        assert current.version == 3 and current.translations[0].slug == "renomme"
        assert current.languages == ["fr", "ht"]
        assert len(await service.revisions(actors.editor.principal, first.id, 20, 0)) == 3
        assert len(await service.events(actors.editor.principal, first.id, 20, 0)) == 3
        assert (await service.get(actors.editor.principal, second.id)).version == 1


async def test_stale_versions_and_unknown_language_or_revision_do_not_overwrite(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        with pytest.raises(EditorialVersionConflict):
            await service.add_translation(
                actors.editor.principal,
                article.id,
                TranslationCreate(
                    expected_version=9,
                    language="ht",
                    slug="x",
                    title="X",
                    excerpt="X",
                    body="X",
                ),
            )
        with pytest.raises(EditorialVersionConflict):
            await service.update_translation(
                actors.editor.principal,
                article.id,
                "fr",
                TranslationUpdate(
                    expected_version=9,
                    slug="x",
                    title="X",
                    excerpt="X",
                    body="X",
                ),
            )
        with pytest.raises(EditorialVersionConflict):
            await service.restore(
                actors.editor.principal,
                article.id,
                PublicationRestore(
                    expected_version=9,
                    revision_version=1,
                    reason="X",
                ),
            )
        with pytest.raises(EditorialNotFound):
            await service.update_translation(
                actors.editor.principal,
                article.id,
                "en",
                TranslationUpdate(
                    expected_version=1,
                    slug="x",
                    title="X",
                    excerpt="X",
                    body="X",
                ),
            )
        with pytest.raises(EditorialNotFound):
            await service.revision(actors.editor.principal, article.id, 9)
        with pytest.raises(EditorialNotFound):
            await service.restore(
                actors.editor.principal,
                article.id,
                PublicationRestore(
                    expected_version=1,
                    revision_version=9,
                    reason="X",
                ),
            )
        assert (await service.get(actors.editor.principal, article.id)).version == 1


async def test_reader_and_reporters_cannot_access_or_modify_editorial_material(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        for actor in (actors.reader, actors.reporter, actors.other):
            for operation, args in (
                (service.list_publications, (None, None, 20, 0)),
                (service.get, (article.id,)),
                (service.translation, (article.id, "fr")),
                (service.revisions, (article.id, 20, 0)),
                (service.events, (article.id, 20, 0)),
                (
                    service.create,
                    (
                        PublicationCreate(
                            source_report_id=article.source_report_id,
                            language="fr",
                            slug="x",
                            title="X",
                            excerpt="X",
                            body="X",
                        ),
                    ),
                ),
                (
                    service.add_translation,
                    (
                        article.id,
                        TranslationCreate(
                            expected_version=1,
                            language="ht",
                            slug="x",
                            title="X",
                            excerpt="X",
                            body="X",
                        ),
                    ),
                ),
                (
                    service.update_translation,
                    (
                        article.id,
                        "fr",
                        TranslationUpdate(
                            expected_version=1, slug="x", title="X", excerpt="X", body="X"
                        ),
                    ),
                ),
                (
                    service.restore,
                    (
                        article.id,
                        PublicationRestore(expected_version=1, revision_version=9, reason="X"),
                    ),
                ),
            ):
                with pytest.raises(PermissionDenied):
                    await operation(actor.principal, *args)


async def test_live_session_account_and_role_revocations_are_enforced(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    actor = actors.editor
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        await auth_db.connection.execute(
            update(AuthSession)
            .where(AuthSession.id == actor.principal.session_id)
            .values(mfa_verified=False)
        )
        assert (await service.get(actor.principal, article.id)).id == article.id
        await auth_db.connection.execute(
            update(AuthSession)
            .where(AuthSession.id == actor.principal.session_id)
            .values(mfa_verified=True, revoked_at=utcnow())
        )
        with pytest.raises(AuthError):
            await service.get(actor.principal, article.id)
        await auth_db.connection.execute(
            update(AuthSession)
            .where(AuthSession.id == actor.principal.session_id)
            .values(revoked_at=None, access_expires_at=utcnow() - timedelta(seconds=1))
        )
        with pytest.raises(AuthError):
            await service.get(actor.principal, article.id)
        await auth_db.connection.execute(
            update(AuthSession)
            .where(AuthSession.id == actor.principal.session_id)
            .values(access_expires_at=utcnow() + timedelta(minutes=15))
        )
        await auth_db.connection.execute(
            update(User).where(User.id == actor.principal.user_id).values(status="suspended")
        )
        with pytest.raises(AuthError):
            await service.get(actor.principal, article.id)
        await auth_db.connection.execute(
            update(User).where(User.id == actor.principal.user_id).values(status="active")
        )
        await auth_db.connection.execute(
            update(UserRole)
            .where(UserRole.user_id == actor.principal.user_id)
            .values(revoked_at=utcnow())
        )
        with pytest.raises(PermissionDenied):
            await service.get(actor.principal, article.id)


async def test_create_requires_source_access_and_restore_requires_both_grants(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    role_id = await auth_db.connection.scalar(select(Role.id).where(Role.code == "editor"))
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        for code, operation in (
            ("reporting.read_all", "create"),
            ("publications.restore", "restore"),
            ("publications.write", "restore"),
        ):
            permission_id = await auth_db.connection.scalar(
                select(Permission.id).where(Permission.code == code)
            )
            await auth_db.connection.execute(
                delete(RolePermission).where(
                    RolePermission.role_id == role_id,
                    RolePermission.permission_id == permission_id,
                )
            )
            with pytest.raises(PermissionDenied):
                if operation == "create":
                    await service.create(
                        actors.editor.principal,
                        PublicationCreate(
                            source_report_id=article.source_report_id,
                            language="fr",
                            slug="x",
                            title="X",
                            excerpt="X",
                            body="X",
                        ),
                    )
                else:
                    await service.restore(
                        actors.editor.principal,
                        article.id,
                        PublicationRestore(
                            expected_version=1,
                            revision_version=9,
                            reason="X",
                        ),
                    )
            await auth_db.connection.execute(
                RolePermission.__table__.insert().values(
                    role_id=role_id,
                    permission_id=permission_id,
                )
            )


async def test_database_preserves_history_origin_and_constraints(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    article = await publication(auth_db, reporting_actors)
    for statement, message in (
        (delete(PublicationRevision), "Editorial history is immutable"),
        (update(PublicationRevision).values(snapshot={}), "Editorial history is immutable"),
        (delete(PublicationEvent), "Editorial history is immutable"),
        (update(PublicationEvent).values(details={}), "Editorial history is immutable"),
        (update(Publication).values(source_report_version=1), "Publication origin is immutable"),
        (
            update(Publication).values(source_report_id=uuid.uuid4()),
            "Publication origin is immutable",
        ),
        (
            update(Publication).values(created_by=reporting_actors.admin.principal.user_id),
            "Publication origin is immutable",
        ),
    ):
        with pytest.raises(DBAPIError, match=message):
            async with auth_db.connection.begin_nested():
                await auth_db.connection.execute(statement)
    for statement in (
        update(Publication).values(status="published"),
        update(Publication).values(version=0),
        update(PublicationTranslation).values(language="es"),
        update(PublicationTranslation).values(slug="Bad Slug"),
        update(PublicationTranslation).values(publication_id=uuid.uuid4()),
        PublicationEvent.__table__.insert().values(
            id=uuid.uuid4(),
            publication_id=article.id,
            version=99,
            actor_id=reporting_actors.editor.principal.user_id,
            action="translation.updated",
            details={},
        ),
    ):
        with pytest.raises(IntegrityError):
            async with auth_db.connection.begin_nested():
                await auth_db.connection.execute(statement)
    assert (
        await auth_db.connection.scalar(select(func.count()).select_from(PublicationRevision)) == 1
    )
    assert await auth_db.connection.scalar(select(func.count()).select_from(ReportRevision)) == 3


async def test_failed_snapshot_rolls_back_translation_version_and_audit(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)

        async def fail_record(*args: object, **kwargs: object) -> None:
            await auth.session.flush()
            raise RuntimeError("Simulated editorial audit failure")

        monkeypatch.setattr(service, "_record", fail_record)
        with pytest.raises(RuntimeError, match="audit failure"):
            await service.update_translation(
                actors.editor.principal,
                article.id,
                "fr",
                TranslationUpdate(
                    expected_version=1,
                    slug="change",
                    title="Change",
                    excerpt="Change",
                    body="Change",
                ),
            )
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        current = await service.get(actors.editor.principal, article.id)
        assert current.version == 1 and current.translations[0].body == "Article redige"
        assert len(await service.revisions(actors.editor.principal, article.id, 20, 0)) == 1
        assert len(await service.events(actors.editor.principal, article.id, 20, 0)) == 1


async def test_editorial_migration_preserves_grants_and_refuses_data_loss(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    await publication(auth_db, reporting_actors)
    permission_id = await auth_db.connection.scalar(
        select(Permission.id).where(Permission.code == "publications.read")
    )
    role_id = await auth_db.connection.scalar(select(Role.id).where(Role.code == "reader"))
    await auth_db.connection.execute(
        RolePermission.__table__.insert().values(
            role_id=role_id,
            permission_id=permission_id,
        )
    )
    before = await auth_db.connection.scalar(select(func.count()).select_from(RolePermission))

    def check_migration(connection: Connection) -> None:
        revision = ScriptDirectory.from_config(Config("alembic.ini")).get_revision(
            "0005_publications_revisions"
        )
        assert revision is not None
        with Operations.context(MigrationContext.configure(connection)):
            revision.module.seed_permissions()
            revision.module.seed_permissions()
            with pytest.raises(RuntimeError, match="must be preserved"):
                revision.module.downgrade()

    await auth_db.connection.run_sync(check_migration)
    assert (
        await auth_db.connection.scalar(select(func.count()).select_from(RolePermission)) == before
    )
    assert (
        await auth_db.connection.scalar(select(func.count()).select_from(PublicationRevision)) == 1
    )


async def test_editorial_list_filters_language_source_and_paginates(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    first = await publication(auth_db, actors, "premier")
    second = await publication(auth_db, actors, "second")
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        await service.add_translation(
            actors.editor.principal,
            first.id,
            TranslationCreate(
                expected_version=1,
                language="ht",
                slug="premye",
                title="Premye",
                excerpt="Anket",
                body="Atik",
            ),
        )
        assert [
            row.id
            for row in await service.list_publications(actors.editor.principal, "ht", None, 20, 0)
        ] == [first.id]
        assert [
            row.id
            for row in await service.list_publications(
                actors.editor.principal, None, second.source_report_id, 20, 0
            )
        ] == [second.id]
        page1 = await service.list_publications(actors.editor.principal, None, None, 1, 0)
        page2 = await service.list_publications(actors.editor.principal, None, None, 1, 1)
        assert len(page1) == len(page2) == 1 and page1[0].id != page2[0].id
        assert await service.list_publications(actors.editor.principal, "en", None, 20, 0) == []
        assert "body" not in page1[0].model_dump()
