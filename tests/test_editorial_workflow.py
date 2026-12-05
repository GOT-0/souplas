import uuid

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.exc import DBAPIError

from conftest import AuthDatabase, ReportingActors
from souplas.domains.auth.errors import AuthError
from souplas.domains.editorial.errors import (
    EditorialError,
    EditorialNotFound,
    EditorialSlugConflict,
    EditorialVersionConflict,
)
from souplas.domains.editorial.public import PublicPublicationService
from souplas.domains.editorial.service import EditorialService
from souplas.domains.identity.rbac import PermissionDenied
from souplas.models.auth import AuthSession
from souplas.models.editorial import LiveTranslation, PublicationEvent, PublicationRevision
from souplas.models.identity import Permission, Role, RolePermission, User, UserRole
from souplas.schemas.editorial import (
    PublicationAction,
    PublicationResponse,
    PublicationRestore,
    PublicationReview,
    TranslationUpdate,
    WithdrawalCreate,
    WithdrawalDecision,
)
from test_editorial import publication


async def approved(
    db: AuthDatabase, actors: ReportingActors, slug: str = "acces-eau"
) -> PublicationResponse:
    article = await publication(db, actors, slug)
    async with db.service() as auth:
        service = EditorialService(auth)
        article = await service.submit(actors.editor.principal, article.id, article.version)
        return await service.review(
            actors.admin.principal,
            article.id,
            PublicationReview(expected_version=article.version, decision="approve"),
        )


async def released(db: AuthDatabase, actors: ReportingActors) -> PublicationResponse:
    article = await approved(db, actors)
    async with db.service() as auth:
        return await EditorialService(auth).publish(
            actors.super_admin.principal, article.id, article.version
        )


async def test_release_requires_approval_and_preserves_decision_history(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        with pytest.raises(EditorialError):
            await service.publish(actors.super_admin.principal, article.id, 1)
        article = await service.submit(actors.editor.principal, article.id, 1)
        assert (
            article.status == "submitted"
            and article.submitted_by == actors.editor.principal.user_id
        )
        with pytest.raises(PermissionDenied):
            await service.review(
                actors.editor.principal,
                article.id,
                PublicationReview(expected_version=2, decision="approve"),
            )
        article = await service.review(
            actors.admin.principal,
            article.id,
            PublicationReview(expected_version=2, decision="approve"),
        )
        assert (
            article.status == "approved" and article.approved_by == actors.admin.principal.user_id
        )
        article = await service.publish(actors.super_admin.principal, article.id, 3)
        assert (
            article.status == "published"
            and article.version == 4
            and article.published_version == 3
        )
        events = await service.events(actors.editor.principal, article.id, 20, 0)
        assert [event.action for event in events] == [
            "publication.created",
            "publication.submitted",
            "publication.approved",
            "publication.published",
        ]
        assert events[-1].details["approved_version"] == 3
        revisions = await service.revisions(actors.editor.principal, article.id, 20, 0)
        assert len(revisions) == 4
    async with auth_db.factory() as session:
        public = await PublicPublicationService(session).get("fr", "acces-eau")
        assert public.body == "Article redige" and public.published_at == article.published_at
        assert set(public.model_dump()) == {
            "id",
            "language",
            "slug",
            "title",
            "excerpt",
            "body",
            "published_at",
            "geographic_scope",
            "category",
            "topics",
            "country_code",
            "department_code",
            "locality",
            "continent",
            "media",
            "available_languages",
        }
        assert public.available_languages == {"fr": "acces-eau"}
        assert "Notes originales" not in public.model_dump_json()
    assert await auth_db.connection.scalar(select(LiveTranslation.version)) == 3


async def test_pending_withdrawal_survives_republication_and_audit_failure(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actors = reporting_actors
    article = await released(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        request = await service.request_withdrawal(
            actors.admin.principal,
            article.id,
            WithdrawalCreate(
                expected_version=article.version, reason="Vérifier", request_id=uuid.uuid4()
            ),
        )
        draft = await service.reopen(
            actors.editor.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Corriger"),
        )
        submitted = await service.submit(actors.editor.principal, article.id, draft.version)
        reviewed = await service.review(
            actors.admin.principal,
            article.id,
            PublicationReview(expected_version=submitted.version, decision="approve"),
        )
        updated = await service.publish(actors.super_admin.principal, article.id, reviewed.version)
        decision = WithdrawalDecision(
            expected_version=updated.version, decision="accept", reason="Archiver"
        )

        async def fail_after_flush(*args, **kwargs):
            await auth.session.flush()
            raise RuntimeError("audit indisponible")

        with monkeypatch.context() as patch:
            patch.setattr(service, "_record", fail_after_flush)
            with pytest.raises(RuntimeError, match="audit indisponible"):
                await service.decide_withdrawal(
                    actors.super_admin.principal, article.id, request.id, decision
                )
        assert (
            await service.get(actors.admin.principal, article.id)
        ).published_version == updated.published_version
        pending = await service.withdrawals(actors.admin.principal, article.id, "pending", 10, 0)
        assert len(pending) == 1 and pending[0].public_version == article.published_version
        accepted = await service.decide_withdrawal(
            actors.super_admin.principal, article.id, request.id, decision
        )
        assert (
            accepted.decision_public_version == updated.published_version != request.public_version
        )


async def test_drafts_and_approved_articles_are_not_public(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    article = await approved(auth_db, reporting_actors)
    async with auth_db.factory() as session:
        public = PublicPublicationService(session)
        assert await public.list_publications("fr", 20, 0) == []
        with pytest.raises(EditorialNotFound):
            await public.get("fr", article.translations[0].slug)


@pytest.mark.parametrize("operation", ["submit", "review", "publish", "reopen", "withdraw"])
async def test_workflow_checks_rbac_before_mutation(
    auth_db: AuthDatabase, reporting_actors: ReportingActors, operation: str
) -> None:
    article = await publication(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        for actor in (reporting_actors.reporter, reporting_actors.reader):
            with pytest.raises(PermissionDenied):
                if operation in ("submit", "publish"):
                    await getattr(service, operation)(actor.principal, article.id, 1)
                elif operation == "review":
                    await service.review(
                        actor.principal,
                        article.id,
                        PublicationReview(expected_version=1, decision="approve"),
                    )
                else:
                    await getattr(service, operation)(
                        actor.principal,
                        article.id,
                        PublicationAction(expected_version=1, reason="Motif"),
                    )
        assert (await service.get(reporting_actors.editor.principal, article.id)).version == 1


async def test_only_super_admin_can_publish_or_withdraw_even_with_a_legacy_grant(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    article = await approved(auth_db, reporting_actors)
    admin_role = await auth_db.connection.scalar(select(Role.id).where(Role.code == "admin"))
    for code in ("publications.publish", "publications.withdraw"):
        permission = await auth_db.connection.scalar(
            select(Permission.id).where(Permission.code == code)
        )
        await auth_db.connection.execute(
            insert(RolePermission).values(role_id=admin_role, permission_id=permission)
        )
    async with auth_db.service() as auth:
        for actor in (reporting_actors.editor, reporting_actors.admin):
            with pytest.raises(PermissionDenied):
                await EditorialService(auth).publish(actor.principal, article.id, 3)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.publish(reporting_actors.super_admin.principal, article.id, 3)
        for actor in (reporting_actors.editor, reporting_actors.admin):
            with pytest.raises(PermissionDenied):
                await service.withdraw(
                    actor.principal,
                    article.id,
                    PublicationAction(expected_version=4, reason="Motif"),
                )


async def test_corrections_require_resubmission_and_keep_rejection_reason(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.submit(actors.editor.principal, article.id, 1)
        with pytest.raises(EditorialError):
            await service.review(
                actors.admin.principal,
                article.id,
                PublicationReview(expected_version=2, decision="request_changes"),
            )
        article = await service.review(
            actors.admin.principal,
            article.id,
            PublicationReview(
                expected_version=2, decision="request_changes", reason="Verifier le titre"
            ),
        )
        assert article.status == "changes_requested" and article.approved_by is None
        events = await service.events(actors.admin.principal, article.id, 20, 0)
        assert events[-1].details["reason"] == "Verifier le titre"
        with pytest.raises(EditorialError):
            await service.publish(actors.super_admin.principal, article.id, 3)
        article = await service.update_translation(
            actors.editor.principal,
            article.id,
            "fr",
            TranslationUpdate(
                expected_version=3,
                slug="acces-eau",
                title="Titre verifie",
                excerpt="Resume",
                body="Article corrige",
            ),
        )
        assert article.status == "draft" and article.submitted_by is None
        article = await service.submit(actors.editor.principal, article.id, 4)
        article = await service.review(
            actors.admin.principal,
            article.id,
            PublicationReview(expected_version=5, decision="approve"),
        )
        assert article.version == 6 and article.status == "approved"


async def test_historical_contributor_cannot_review_even_with_admin_role(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.update_translation(
            actors.admin.principal,
            article.id,
            "fr",
            TranslationUpdate(
                expected_version=1,
                slug="acces-eau",
                title="Titre",
                excerpt="Resume",
                body="Modifie",
            ),
        )
        article = await service.restore(
            actors.editor.principal,
            article.id,
            PublicationRestore(
                expected_version=2, revision_version=1, reason="Revenir au contenu initial"
            ),
        )
        article = await service.submit(actors.editor.principal, article.id, 3)
        with pytest.raises(PermissionDenied):
            await service.review(
                actors.admin.principal,
                article.id,
                PublicationReview(expected_version=4, decision="approve"),
            )
        assert (await service.get(actors.editor.principal, article.id)).status == "submitted"
    await auth_db.grant_super_admin(actors.admin.principal.user_id)
    async with auth_db.service() as auth:
        reviewed = await EditorialService(auth).review(
            actors.admin.principal,
            article.id,
            PublicationReview(expected_version=4, decision="approve"),
        )
        assert reviewed.status == "approved"
    details = await auth_db.connection.scalar(
        select(PublicationEvent.details).where(
            PublicationEvent.publication_id == article.id,
            PublicationEvent.action == "publication.approved",
        )
    )
    assert details is not None and details["super_admin_override"] is True
    assert (
        await auth_db.connection.scalar(
            select(PublicationRevision.id).where(
                PublicationRevision.publication_id == article.id,
                PublicationRevision.version == reviewed.version,
            )
        )
        is not None
    )


async def test_submitter_cannot_approve_another_authors_article(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        await service.submit(actors.admin.principal, article.id, 1)
        with pytest.raises(PermissionDenied):
            await service.review(
                actors.admin.principal,
                article.id,
                PublicationReview(expected_version=2, decision="approve"),
            )


async def test_reopen_keeps_last_release_until_new_approval_and_publish(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await released(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        for operation in ("update", "restore"):
            with pytest.raises(EditorialError):
                if operation == "update":
                    await service.update_translation(
                        actors.editor.principal,
                        article.id,
                        "fr",
                        TranslationUpdate(
                            expected_version=4,
                            slug="nouveau",
                            title="Nouveau",
                            excerpt="Resume",
                            body="Nouveau",
                        ),
                    )
                else:
                    await service.restore(
                        actors.editor.principal,
                        article.id,
                        PublicationRestore(expected_version=4, revision_version=1, reason="Retour"),
                    )
        article = await service.reopen(
            actors.editor.principal,
            article.id,
            PublicationAction(expected_version=4, reason="Correction"),
        )
        assert (
            article.status == "draft"
            and article.published_version == 3
            and article.approved_by is None
        )
        article = await service.update_translation(
            actors.editor.principal,
            article.id,
            "fr",
            TranslationUpdate(
                expected_version=5,
                slug="nouveau",
                title="Nouveau",
                excerpt="Resume",
                body="Contenu corrige",
            ),
        )
    async with auth_db.factory() as session:
        public = PublicPublicationService(session)
        assert (await public.get("fr", "acces-eau")).body == "Article redige"
        with pytest.raises(EditorialNotFound):
            await public.get("fr", "nouveau")
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        await service.submit(actors.editor.principal, article.id, 6)
        await service.review(
            actors.admin.principal,
            article.id,
            PublicationReview(expected_version=7, decision="approve"),
        )
        article = await service.publish(actors.super_admin.principal, article.id, 8)
        assert article.published_version == 8
    async with auth_db.factory() as session:
        public = PublicPublicationService(session)
        assert (await public.get("fr", "nouveau")).body == "Contenu corrige"
        with pytest.raises(EditorialNotFound):
            await public.get("fr", "acces-eau")


async def test_withdraw_hides_release_and_reopen_requires_new_approval(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await released(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        article = await service.withdraw(
            actors.super_admin.principal,
            article.id,
            PublicationAction(expected_version=4, reason="Information a verifier"),
        )
        assert (
            article.status == "withdrawn"
            and article.published_at is None
            and article.published_version is None
        )
        events = await service.events(actors.admin.principal, article.id, 20, 0)
        assert events[-1].details["reason"] == "Information a verifier"
        article = await service.reopen(
            actors.editor.principal,
            article.id,
            PublicationAction(expected_version=5, reason="Nouvelle verification"),
        )
        with pytest.raises(EditorialError):
            await service.publish(actors.super_admin.principal, article.id, 6)
    async with auth_db.factory() as session:
        public = PublicPublicationService(session)
        assert await public.list_publications("fr", 20, 0) == []
        with pytest.raises(EditorialNotFound):
            await public.get("fr", "acces-eau")


async def test_workflow_rejects_stale_versions_and_double_decisions(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    article = await approved(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        with pytest.raises(EditorialVersionConflict):
            await service.publish(actors.super_admin.principal, article.id, 2)
        with pytest.raises(EditorialError):
            await service.submit(actors.editor.principal, article.id, 3)
        with pytest.raises(EditorialError):
            await service.review(
                actors.admin.principal,
                article.id,
                PublicationReview(expected_version=3, decision="approve"),
            )
        article = await service.publish(actors.super_admin.principal, article.id, 3)
        with pytest.raises(EditorialVersionConflict):
            await service.withdraw(
                actors.super_admin.principal,
                article.id,
                PublicationAction(expected_version=3, reason="Motif"),
            )
        with pytest.raises(EditorialError):
            await service.publish(actors.super_admin.principal, article.id, 4)


@pytest.mark.parametrize("failure", ["session", "account", "role"])
async def test_decision_rechecks_live_authorization(
    auth_db: AuthDatabase, reporting_actors: ReportingActors, failure: str
) -> None:
    actors = reporting_actors
    article = await publication(auth_db, actors)
    async with auth_db.service() as auth:
        await EditorialService(auth).submit(actors.editor.principal, article.id, 1)
    expected = PermissionDenied
    if failure == "session":
        from souplas.domains.auth.security import utcnow

        await auth_db.connection.execute(
            update(AuthSession)
            .where(AuthSession.id == actors.admin.principal.session_id)
            .values(revoked_at=utcnow())
        )
        expected = AuthError
    elif failure == "account":
        await auth_db.connection.execute(
            update(User).where(User.id == actors.admin.principal.user_id).values(status="suspended")
        )
        expected = AuthError
    else:
        from souplas.domains.auth.security import utcnow

        await auth_db.connection.execute(
            update(UserRole)
            .where(UserRole.user_id == actors.admin.principal.user_id)
            .values(revoked_at=utcnow())
        )
    async with auth_db.service() as auth:
        with pytest.raises(expected):
            await EditorialService(auth).review(
                actors.admin.principal,
                article.id,
                PublicationReview(expected_version=2, decision="approve"),
            )


@pytest.mark.parametrize("operation", ["publish", "withdraw"])
async def test_release_changes_roll_back_with_history_failure(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    actors = reporting_actors
    article = (
        await approved(auth_db, actors)
        if operation == "publish"
        else await released(auth_db, actors)
    )
    async with auth_db.service() as auth:
        service = EditorialService(auth)

        async def fail(*args, **kwargs):
            await auth.session.flush()
            raise RuntimeError("Simulated history failure")

        monkeypatch.setattr(service, "_record", fail)
        with pytest.raises(RuntimeError, match="history failure"):
            if operation == "publish":
                await service.publish(actors.super_admin.principal, article.id, 3)
            else:
                await service.withdraw(
                    actors.super_admin.principal,
                    article.id,
                    PublicationAction(expected_version=4, reason="Motif"),
                )
        current = await service.get(actors.admin.principal, article.id)
        assert current.version == article.version and current.status == article.status
    async with auth_db.factory() as session:
        rows = await PublicPublicationService(session).list_publications("fr", 20, 0)
        assert len(rows) == (0 if operation == "publish" else 1)


async def test_live_slug_collision_rolls_back_publication(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    actors = reporting_actors
    first = await released(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        await service.reopen(
            actors.editor.principal,
            first.id,
            PublicationAction(expected_version=4, reason="Changer le slug"),
        )
        await service.update_translation(
            actors.editor.principal,
            first.id,
            "fr",
            TranslationUpdate(
                expected_version=5, slug="nouveau", title="Titre", excerpt="Resume", body="Corrige"
            ),
        )
    second = await approved(auth_db, actors)
    async with auth_db.service() as auth:
        service = EditorialService(auth)
        with pytest.raises(EditorialSlugConflict):
            await service.publish(actors.super_admin.principal, second.id, 3)
        assert (await service.get(actors.admin.principal, second.id)).status == "approved"
    async with auth_db.factory() as session:
        assert (await PublicPublicationService(session).get("fr", "acces-eau")).id == first.id


async def test_database_release_guard_rejects_draft_and_changed_content(
    auth_db: AuthDatabase, reporting_actors: ReportingActors
) -> None:
    article = await approved(auth_db, reporting_actors)
    for version, body in ((1, "Article redige"), (3, "Contenu non approuve")):
        with pytest.raises(DBAPIError, match="approved immutable translation"):
            async with auth_db.connection.begin_nested():
                await auth_db.connection.execute(
                    LiveTranslation.__table__.insert().values(
                        id=uuid.uuid4(),
                        publication_id=article.id,
                        version=version,
                        language="fr",
                        slug="acces-eau",
                        title="Acces a l'eau",
                        excerpt="Enquete dans la commune",
                        body=body,
                    )
                )
