import pytest
from sqlalchemy import select

from conftest import AuthDatabase, ReportingActors
from souplas.domains.editorial.errors import EditorialError, EditorialNotFound
from souplas.domains.editorial.public import PublicPublicationService
from souplas.domains.editorial.service import EditorialService
from souplas.domains.identity.rbac import PermissionDenied
from souplas.models.identity import Role, UserRole
from souplas.schemas.editorial import (
    DirectPublish,
    PublicationAction,
    PublicationCreate,
    PublicationReview,
    TranslationAssignment,
    TranslationCreate,
    TranslationReview,
    TranslationUpdate,
)
from test_editorial import publication
from test_editorial_workflow import released


async def test_rejection_requires_reason_and_super_admin_reopening(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.submit(actors.editor.principal, article.id, article.version)
        with pytest.raises(EditorialError):
            await service.review(
                actors.admin.principal,
                article.id,
                PublicationReview(expected_version=article.version, decision="reject"),
            )
        article = await service.review(
            actors.admin.principal,
            article.id,
            PublicationReview(
                expected_version=article.version,
                decision="reject",
                reason="Sources insuffisantes",
            ),
        )
        assert article.status == "rejected"
        with pytest.raises(PermissionDenied):
            await service.reopen(
                actors.editor.principal,
                article.id,
                PublicationAction(expected_version=article.version, reason="Relancer"),
            )
        article = await service.reopen(
            actors.super_admin.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Nouvelle enquête"),
        )
        assert article.status == "draft"
        assert [
            event.action
            for event in await service.events(actors.admin.principal, article.id, 20, 0)
        ][-2:] == ["publication.rejected", "publication.reopened"]


async def test_super_admin_direct_publish_records_both_decisions(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.create(
            actors.super_admin.principal,
            PublicationCreate(
                language="fr",
                title="Tribune indépendante",
                excerpt="Résumé public",
                body="Contenu publié",
                public_references="Tribune fictive : opinion originale de la rédaction.",
                geographic_scope="national",
                category="editorial",
            ),
        )
        with pytest.raises(PermissionDenied):
            await service.direct_publish(
                actors.admin.principal,
                article.id,
                DirectPublish(
                    expected_version=article.version,
                    reason="Validation directe",
                    confirm_exception=True,
                ),
            )
        article = await service.direct_publish(
            actors.super_admin.principal,
            article.id,
            DirectPublish(
                expected_version=article.version,
                reason="Validation directe",
                confirm_exception=True,
            ),
        )
        assert article.status == "published" and article.version == 4
        events = await service.events(actors.super_admin.principal, article.id, 20, 0)
        assert [event.action for event in events] == [
            "publication.created",
            "publication.submitted",
            "publication.approved",
            "publication.published",
        ]
        assert events[-2].details["super_admin_override"] is True
        assert events[-1].details["direct_exception"] is True


async def test_assigned_translation_has_independent_release_and_withdrawal(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await released(auth_db, actors)
    translator_role = await auth_db.connection.scalar(
        select(Role.id).where(Role.code == "translator")
    )
    editor_role = await auth_db.connection.scalar(select(Role.id).where(Role.code == "editor"))
    for role_id in (translator_role, editor_role):
        await auth_db.connection.execute(
            UserRole.__table__.insert().values(
                user_id=actors.reader.principal.user_id, role_id=role_id
            )
        )
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.add_translation(
            actors.editor.principal,
            article.id,
            TranslationCreate(
                expected_version=article.version,
                language="en",
                slug="water-access",
                title="Water access",
                excerpt="Original draft",
                body="First draft",
                public_references="Fiction : travail original pour le test.",
            ),
        )
        article = await service.assign_translation(
            actors.admin.principal,
            article.id,
            "en",
            TranslationAssignment(
                expected_version=article.version,
                assigned_to=actors.reader.principal.user_id,
                source_version=3,
            ),
        )
        with pytest.raises(PermissionDenied):
            await service.get(actors.reader.principal, article.id)
        assert await service.list_publications(actors.reader.principal, None, None, 20, 0) == []
        assigned = await service.assigned_translation(actors.reader.principal, article.id, "en")
        assert assigned.reference.body == "Article redige"
        assert assigned.workflow.source_version == 3
        assert "translation.assigned" in [
            item.action for item in await service.notifications(actors.reader.principal)
        ]
        assigned = await service.update_assigned_translation(
            actors.reader.principal,
            article.id,
            "en",
            TranslationUpdate(
                expected_version=assigned.version,
                slug="water-access",
                title="Water access",
                excerpt="Translation",
                body="Translated body",
            ),
        )
        assigned = await service.submit_translation(
            actors.reader.principal, article.id, "en", assigned.version
        )
        assert "translation.submitted" in [
            item.action for item in await service.notifications(actors.admin.principal)
        ]
        with pytest.raises(PermissionDenied):
            await service.review_translation(
                actors.reader.principal,
                article.id,
                "en",
                TranslationReview(expected_version=assigned.version, decision="approve"),
            )
        article = await service.review_translation(
            actors.admin.principal,
            article.id,
            "en",
            TranslationReview(expected_version=assigned.version, decision="approve"),
        )
        assert "translation.approved" in [
            item.action for item in await service.notifications(actors.super_admin.principal)
        ]
        with pytest.raises(PermissionDenied):
            await service.publish_translation(
                actors.admin.principal, article.id, "en", article.version
            )
        article = await service.publish_translation(
            actors.super_admin.principal, article.id, "en", article.version
        )
        assert article.published_version == 3
        assert (
            next(w for w in article.translation_workflows if w.language == "en").published_version
            == 8
        )
        with pytest.raises(EditorialError):
            await service.update_assigned_translation(
                actors.reader.principal,
                article.id,
                "en",
                TranslationUpdate(
                    expected_version=article.version,
                    slug="changed-url",
                    title="Changed",
                    excerpt="Translation",
                    body="Changed body",
                ),
            )
    async with auth_db.factory() as session:
        public = PublicPublicationService(session)
        assert (await public.get("fr", "acces-eau")).body == "Article redige"
        assert (await public.get("en", "water-access")).body == "Translated body"
        assert (await public.get("en", "water-access")).public_updated_at is None
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.reopen(
            actors.editor.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Correction française"),
        )
        article = await service.update_translation(
            actors.editor.principal,
            article.id,
            "fr",
            TranslationUpdate(
                expected_version=article.version,
                slug="acces-eau",
                title="Acces a l'eau",
                excerpt="Enquête corrigée",
                body="Texte français corrigé",
            ),
        )
        article = await service.submit(actors.editor.principal, article.id, article.version)
        article = await service.review(
            actors.admin.principal,
            article.id,
            PublicationReview(expected_version=article.version, decision="approve"),
        )
        article = await service.publish(actors.super_admin.principal, article.id, article.version)
    async with auth_db.factory() as session:
        public = PublicPublicationService(session)
        assert (await public.get("fr", "acces-eau")).body == "Texte français corrigé"
        assert (await public.get("en", "water-access")).body == "Translated body"
        assert (await public.get("fr", "acces-eau")).public_updated_at is not None
        assert (await public.get("en", "water-access")).public_updated_at is None
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        await service.withdraw_translation(
            actors.super_admin.principal,
            article.id,
            "en",
            PublicationAction(expected_version=article.version, reason="Correction nécessaire"),
        )
    async with auth_db.factory() as session:
        public = PublicPublicationService(session)
        assert (await public.get("fr", "acces-eau")).body == "Texte français corrigé"
        with pytest.raises(EditorialNotFound):
            await public.get("en", "water-access")
