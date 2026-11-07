import uuid
from datetime import timedelta

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError

from conftest import AuthDatabase, ReportingActor, ReportingActors
from souplas.domains.auth.errors import AuthError, MFASetupRequired, RateLimited
from souplas.domains.auth.security import utcnow
from souplas.domains.community.errors import (
    CommunityError,
    CommunityNotFound,
    CommunityVersionConflict,
    DuplicateReport,
)
from souplas.domains.community.public import PublicCommunityService
from souplas.domains.community.service import CommunityService
from souplas.domains.editorial.service import EditorialService
from souplas.domains.identity.rbac import PermissionDenied
from souplas.models.auth import AuthSession
from souplas.models.community import Comment, CommentEvent, CommentReport, ReportEvent
from souplas.models.identity import User, UserProfile, UserRole, UserStatus
from souplas.schemas.community import (
    CommentCreate,
    CommentDelete,
    CommentModeration,
    CommentResponse,
    CommentUpdate,
    ReportCreate,
    ReportResolve,
)
from souplas.schemas.editorial import PublicationAction, PublicationResponse
from test_editorial import publication
from test_editorial_workflow import released


@pytest.fixture
async def article(auth_db: AuthDatabase, reporting_actors: ReportingActors) -> PublicationResponse:
    return await released(auth_db, reporting_actors)


async def comment(
    db: AuthDatabase, article: PublicationResponse, actor: ReportingActor, **data: object
) -> CommentResponse:
    async with db.service() as auth:
        return await CommunityService(auth).create(
            actor.principal,
            article.id,
            CommentCreate.model_validate({"language": "fr", "body": "Mon commentaire", **data}),
        )


async def moderate(
    db: AuthDatabase,
    actor: ReportingActor,
    item: CommentResponse,
    decision: str = "approve",
    reason: str | None = None,
) -> CommentResponse:
    async with db.service() as auth:
        return await CommunityService(auth).moderate(
            actor.principal,
            item.id,
            CommentModeration.model_validate(
                {"expected_version": item.version, "decision": decision, "reason": reason}
            ),
        )


async def visible(
    db: AuthDatabase,
    actors: ReportingActors,
    article: PublicationResponse,
    author: ReportingActor | None = None,
) -> CommentResponse:
    item = await comment(db, article, author or actors.reader)
    moderator = actors.admin if author == actors.editor else actors.editor
    return await moderate(db, moderator, item)


async def test_premoderation_public_privacy_and_name_snapshot(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    item = await comment(auth_db, article, actors.reader)
    assert item.status == "pending" and item.version == 1
    assert item.source_revision == article.published_version
    async with auth_db.factory() as session:
        service = PublicCommunityService(session)
        assert await service.list_comments(article.id, "fr", None, 20, 0) == []
        with pytest.raises(CommunityNotFound):
            await service.get(item.id)
    await auth_db.connection.execute(
        update(UserProfile)
        .where(UserProfile.user_id == actors.reader.principal.user_id)
        .values(display_name="Nouveau nom")
    )
    approved = await moderate(auth_db, actors.editor, item)
    async with auth_db.factory() as session:
        public = await PublicCommunityService(session).get(item.id)
        assert public.author_display_name == "Reporting test"
        assert set(public.model_dump()) == {
            "id",
            "parent_id",
            "language",
            "author_display_name",
            "body",
            "version",
            "created_at",
            "updated_at",
        }
    async with auth_db.service() as auth:
        service = CommunityService(auth)
        assert (await service.get_own(actors.reader.principal, item.id)).status == "approved"
        assert len(await service.own_comments(actors.other.principal, None, 20, 0)) == 0
        assert len(await service.own_comments(actors.reader.principal, "approved", 20, 0)) == 1
        history = await service.comment_events(actors.editor.principal, item.id, 20, 0)
        assert [event.action for event in history] == ["comment.created", "comment.approved"]
        assert history[-1].details["snapshot"]["version"] == approved.version


async def test_draft_missing_article_and_unpublished_language_cannot_be_commented(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    draft = await publication(auth_db, reporting_actors, "autre-article")
    async with auth_db.service() as auth:
        service = CommunityService(auth)
        for identifier, language in ((draft.id, "fr"), (uuid.uuid4(), "fr"), (article.id, "ht")):
            with pytest.raises(CommunityNotFound):
                await service.create(
                    reporting_actors.reader.principal,
                    identifier,
                    CommentCreate(language=language, body="Texte"),
                )
    assert await auth_db.connection.scalar(select(func.count()).select_from(Comment)) == 0


@pytest.mark.parametrize("initial", ["approved", "rejected", "hidden"])
async def test_edits_require_new_review_and_preserve_every_body(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
    initial: str,
) -> None:
    actors = reporting_actors
    item = await comment(auth_db, article, actors.reader)
    if initial == "rejected":
        item = await moderate(auth_db, actors.editor, item, "reject", "Hors sujet")
    else:
        item = await moderate(auth_db, actors.editor, item)
        if initial == "hidden":
            item = await moderate(auth_db, actors.editor, item, "hide", "Motif")
    async with auth_db.service() as auth:
        service = CommunityService(auth)
        with pytest.raises(CommunityNotFound):
            await service.update(
                actors.other.principal,
                item.id,
                CommentUpdate(expected_version=item.version, body="Intrusion"),
            )
        with pytest.raises(CommunityVersionConflict):
            await service.update(
                actors.reader.principal,
                item.id,
                CommentUpdate(expected_version=1, body="Version obsolete"),
            )
        changed = await service.update(
            actors.reader.principal,
            item.id,
            CommentUpdate(expected_version=item.version, body="Corrige"),
        )
        assert changed.status == "pending" and changed.version == item.version + 1
        assert changed.moderated_by is None and changed.moderation_reason is None
        events = await service.comment_events(actors.editor.principal, item.id, 20, 0)
        assert events[0].details["snapshot"]["body"] == "Mon commentaire"
        assert events[-1].details["snapshot"]["body"] == "Corrige"
    async with auth_db.factory() as session:
        with pytest.raises(CommunityNotFound):
            await PublicCommunityService(session).get(item.id)
    await moderate(auth_db, actors.editor, changed)


async def test_logical_deletion_is_irreversible_and_keeps_audit(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    item = await visible(auth_db, actors, article)
    async with auth_db.service() as auth:
        service = CommunityService(auth)
        deleted = await service.delete(
            actors.reader.principal,
            item.id,
            CommentDelete(expected_version=item.version, reason="Retrait"),
        )
        assert deleted.status == "deleted" and deleted.body == item.body
        for operation in ("update", "delete", "moderate"):
            with pytest.raises(CommunityError):
                if operation == "update":
                    await service.update(
                        actors.reader.principal,
                        item.id,
                        CommentUpdate(expected_version=deleted.version, body="Retour"),
                    )
                elif operation == "delete":
                    await service.delete(
                        actors.reader.principal,
                        item.id,
                        CommentDelete(expected_version=deleted.version),
                    )
                else:
                    await service.moderate(
                        actors.editor.principal,
                        item.id,
                        CommentModeration(expected_version=deleted.version, decision="approve"),
                    )
        events = await service.comment_events(actors.editor.principal, item.id, 20, 0)
        assert events[-1].action == "comment.deleted"
        assert events[-1].details["reason"] == "Retrait"
    async with auth_db.factory() as session:
        with pytest.raises(CommunityNotFound):
            await PublicCommunityService(session).get(item.id)


async def test_editor_and_admin_cannot_approve_their_own_comments(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    for author, reviewer in (
        (reporting_actors.editor, reporting_actors.admin),
        (reporting_actors.admin, reporting_actors.editor),
    ):
        item = await comment(auth_db, article, author)
        with pytest.raises(PermissionDenied):
            await moderate(auth_db, author, item)
        item = await moderate(auth_db, reviewer, item)
        with pytest.raises(CommunityVersionConflict):
            await moderate(auth_db, reviewer, item.model_copy(update={"version": 1}))
        with pytest.raises(CommunityError):
            await moderate(auth_db, reviewer, item)


@pytest.mark.parametrize("role", ["reader", "reporter"])
async def test_non_moderators_cannot_read_queues_audit_or_make_decisions(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
    role: str,
) -> None:
    item = await comment(auth_db, article, reporting_actors.reader)
    actor = getattr(reporting_actors, role)
    async with auth_db.service() as auth:
        service = CommunityService(auth)
        with pytest.raises(PermissionDenied):
            await service.moderation_comments(actor.principal, None, None, None, 20, 0)
        with pytest.raises(PermissionDenied):
            await service.comment_events(actor.principal, item.id, 20, 0)
        with pytest.raises(PermissionDenied):
            await service.reports(actor.principal, False, None, 20, 0)
        with pytest.raises(PermissionDenied):
            await service.moderate(
                actor.principal, item.id, CommentModeration(expected_version=1, decision="approve")
            )


@pytest.mark.parametrize("revocation", ["inactive", "email", "session", "role", "mfa"])
async def test_authorization_is_rechecked_for_every_comment_write(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
    revocation: str,
) -> None:
    actor = reporting_actors.editor if revocation == "mfa" else reporting_actors.reader
    if revocation in ("inactive", "email"):
        values = (
            {"status": UserStatus.SUSPENDED}
            if revocation == "inactive"
            else {
                "email_verified_at": None,
            }
        )
        await auth_db.connection.execute(
            update(User).where(User.id == actor.principal.user_id).values(**values)
        )
    elif revocation in ("session", "mfa"):
        values = {"revoked_at": utcnow()} if revocation == "session" else {"mfa_verified": False}
        await auth_db.connection.execute(
            update(AuthSession).where(AuthSession.id == actor.principal.session_id).values(**values)
        )
    else:
        await auth_db.connection.execute(
            update(UserRole)
            .where(UserRole.user_id == actor.principal.user_id)
            .values(revoked_at=utcnow())
        )
    expected = (
        MFASetupRequired
        if revocation == "mfa"
        else (PermissionDenied if revocation == "role" else AuthError)
    )
    with pytest.raises(expected):
        await comment(auth_db, article, actor)
    assert await auth_db.connection.scalar(select(func.count()).select_from(Comment)) == 0


async def test_replies_require_current_visible_root_in_same_scope(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    root = await comment(auth_db, article, actors.reader)
    with pytest.raises(CommunityNotFound):
        await comment(auth_db, article, actors.other, parent_id=root.id, parent_version=1)
    root = await moderate(auth_db, actors.editor, root)
    with pytest.raises(CommunityVersionConflict):
        await comment(auth_db, article, actors.other, parent_id=root.id, parent_version=1)
    with pytest.raises(CommunityNotFound):
        await comment(auth_db, article, actors.other, parent_id=uuid.uuid4(), parent_version=1)
    child = await comment(
        auth_db, article, actors.other, parent_id=root.id, parent_version=root.version
    )
    child = await moderate(auth_db, actors.editor, child)
    with pytest.raises(CommunityError):
        await comment(
            auth_db, article, actors.reporter, parent_id=child.id, parent_version=child.version
        )
    async with auth_db.factory() as session:
        public = PublicCommunityService(session)
        assert [row.id for row in await public.list_comments(article.id, "fr", None, 20, 0)] == [
            root.id
        ]
        assert [row.id for row in await public.list_comments(article.id, "fr", root.id, 20, 0)] == [
            child.id
        ]
        with pytest.raises(CommunityNotFound):
            await public.list_comments(article.id, "ht", root.id, 20, 0)
    root = await moderate(auth_db, actors.editor, root, "hide", "Masquer la discussion")
    async with auth_db.factory() as session:
        with pytest.raises(CommunityNotFound):
            await PublicCommunityService(session).get(child.id)
    await moderate(auth_db, actors.admin, root)
    async with auth_db.factory() as session:
        assert (await PublicCommunityService(session).get(child.id)).body == child.body


async def test_edit_or_delete_parent_hides_replies_and_pending_reply_cannot_be_approved(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    root = await visible(auth_db, actors, article)
    reply = await comment(
        auth_db, article, actors.other, parent_id=root.id, parent_version=root.version
    )
    async with auth_db.service() as auth:
        root = await CommunityService(auth).update(
            actors.reader.principal,
            root.id,
            CommentUpdate(expected_version=root.version, body="Nouveau contexte"),
        )
    with pytest.raises(CommunityNotFound):
        await moderate(auth_db, actors.editor, reply)
    root = await moderate(auth_db, actors.editor, root)
    reply = await moderate(auth_db, actors.editor, reply)
    async with auth_db.service() as auth:
        await CommunityService(auth).delete(
            actors.reader.principal, root.id, CommentDelete(expected_version=root.version)
        )
    async with auth_db.factory() as session:
        with pytest.raises(CommunityNotFound):
            await PublicCommunityService(session).get(reply.id)


async def test_withdraw_hides_discussion_but_author_can_still_delete(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    item = await visible(auth_db, actors, article)
    pending = await comment(auth_db, article, actors.other)
    async with auth_db.service() as auth:
        await EditorialService(auth).withdraw(
            actors.admin.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Retrait editorial"),
        )
    with pytest.raises(CommunityNotFound):
        await comment(auth_db, article, actors.reader)
    with pytest.raises(CommunityNotFound):
        await moderate(auth_db, actors.editor, pending)
    async with auth_db.factory() as session:
        service = PublicCommunityService(session)
        with pytest.raises(CommunityNotFound):
            await service.get(item.id)
        with pytest.raises(CommunityNotFound):
            await service.list_comments(article.id, "fr", None, 20, 0)
    async with auth_db.service() as auth:
        result = await CommunityService(auth).delete(
            actors.reader.principal, item.id, CommentDelete(expected_version=item.version)
        )
        assert result.status == "deleted"


async def test_reopening_keeps_live_discussion_and_original_article_revision(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    item = await visible(auth_db, actors, article)
    async with auth_db.service() as auth:
        await EditorialService(auth).reopen(
            actors.editor.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Correction"),
        )
    another = await comment(auth_db, article, actors.other)
    assert another.source_revision == item.source_revision == article.published_version
    async with auth_db.factory() as session:
        assert (await PublicCommunityService(session).get(item.id)).id == item.id


async def test_reporting_requires_visible_current_other_author_and_is_unique_per_revision(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    item = await comment(auth_db, article, actors.reader)
    async with auth_db.service() as auth:
        service = CommunityService(auth)
        data = ReportCreate(expected_version=1, category="spam", reason="Publicite")
        with pytest.raises(CommunityNotFound):
            await service.report(actors.other.principal, item.id, data)
    item = await moderate(auth_db, actors.editor, item)
    async with auth_db.service() as auth:
        service = CommunityService(auth)
        with pytest.raises(CommunityVersionConflict):
            await service.report(actors.other.principal, item.id, data)
        data = data.model_copy(update={"expected_version": item.version})
        with pytest.raises(PermissionDenied):
            await service.report(actors.reader.principal, item.id, data)
        report = await service.report(actors.other.principal, item.id, data)
        with pytest.raises(DuplicateReport):
            await service.report(actors.other.principal, item.id, data)
        await service.report(actors.reporter.principal, item.id, data)
        assert len(await service.reports(actors.other.principal, True, None, 20, 0)) == 1
        assert len(await service.reports(actors.reader.principal, True, None, 20, 0)) == 0
        assert len(await service.reports(actors.editor.principal, False, "open", 20, 0)) == 2
        await service.resolve(
            actors.editor.principal,
            report.id,
            ReportResolve(expected_version=1, decision="dismiss", reason="Recevable"),
        )
        with pytest.raises(DuplicateReport):
            await service.report(actors.other.principal, item.id, data)
        changed = await service.update(
            actors.reader.principal,
            item.id,
            CommentUpdate(expected_version=item.version, body="Autre texte"),
        )
    changed = await moderate(auth_db, actors.editor, changed)
    async with auth_db.service() as auth:
        report = await CommunityService(auth).report(
            actors.other.principal,
            item.id,
            data.model_copy(update={"expected_version": changed.version}),
        )
        assert report.comment_version == changed.version


async def test_resolver_cannot_be_reporter_or_comment_author(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    item = await visible(auth_db, actors, article, actors.editor)
    async with auth_db.service() as auth:
        service = CommunityService(auth)
        report = await service.report(
            actors.admin.principal,
            item.id,
            ReportCreate(expected_version=item.version, category="other", reason="Motif"),
        )
        for actor in (actors.editor, actors.admin):
            with pytest.raises(PermissionDenied):
                await service.resolve(
                    actor.principal,
                    report.id,
                    ReportResolve(expected_version=1, decision="resolve", reason="Examen"),
                )


async def test_resolution_and_hide_are_atomic_and_history_retains_reported_text(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    item = await visible(auth_db, actors, article)
    async with auth_db.service() as auth:
        service = CommunityService(auth)
        report = await service.report(
            actors.other.principal,
            item.id,
            ReportCreate(expected_version=item.version, category="abuse", reason="Insulte"),
        )
        with pytest.raises(CommunityVersionConflict):
            await service.resolve(
                actors.editor.principal,
                report.id,
                ReportResolve(
                    expected_version=1,
                    decision="resolve",
                    reason="Masquage",
                    hide_comment=True,
                    comment_expected_version=1,
                ),
            )
        result = await service.resolve(
            actors.editor.principal,
            report.id,
            ReportResolve(
                expected_version=1,
                decision="resolve",
                reason="Masquage",
                hide_comment=True,
                comment_expected_version=item.version,
            ),
        )
        assert result.status == "resolved" and result.version == 2
        assert (await service.get_own(actors.reader.principal, item.id)).status == "hidden"
        events = await service.report_events(actors.editor.principal, report.id, 20, 0)
        assert [row.action for row in events] == ["report.created", "report.resolved"]
        assert events[0].details["reported_comment"]["body"] == item.body
        with pytest.raises(CommunityError):
            await service.resolve(
                actors.editor.principal,
                report.id,
                ReportResolve(expected_version=2, decision="resolve", reason="Encore"),
            )
        with pytest.raises(CommunityNotFound):
            await service.report(
                actors.reporter.principal,
                item.id,
                ReportCreate(expected_version=1, category="other", reason="Texte prive"),
            )


async def test_old_report_cannot_hide_a_new_comment_revision(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    item = await visible(auth_db, actors, article)
    async with auth_db.service() as auth:
        service = CommunityService(auth)
        report = await service.report(
            actors.other.principal,
            item.id,
            ReportCreate(expected_version=item.version, category="spam", reason="Motif"),
        )
        item = await service.update(
            actors.reader.principal,
            item.id,
            CommentUpdate(expected_version=item.version, body="Corrige"),
        )
    item = await moderate(auth_db, actors.editor, item)
    async with auth_db.service() as auth:
        service = CommunityService(auth)
        with pytest.raises(CommunityVersionConflict):
            await service.resolve(
                actors.editor.principal,
                report.id,
                ReportResolve(
                    expected_version=1,
                    decision="resolve",
                    reason="Ancien contenu",
                    hide_comment=True,
                    comment_expected_version=item.version,
                ),
            )
        assert (await service.get_own(actors.reader.principal, item.id)).status == "approved"
        result = await service.resolve(
            actors.editor.principal,
            report.id,
            ReportResolve(expected_version=1, decision="resolve", reason="Auteur a corrige"),
        )
        assert result.status == "resolved"


async def test_failure_during_resolution_rolls_back_hide_and_both_audits(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actors = reporting_actors
    item = await visible(auth_db, actors, article)
    async with auth_db.service() as auth:
        service = CommunityService(auth)
        report = await service.report(
            actors.other.principal,
            item.id,
            ReportCreate(expected_version=item.version, category="spam", reason="Motif"),
        )
        original = service._record_report

        async def failing(*args: object, **kwargs: object) -> None:
            await original(*args, **kwargs)
            raise RuntimeError("Simulated audit failure")

        monkeypatch.setattr(service, "_record_report", failing)
        with pytest.raises(RuntimeError, match="Simulated audit"):
            await service.resolve(
                actors.editor.principal,
                report.id,
                ReportResolve(
                    expected_version=1,
                    decision="resolve",
                    reason="Masquage",
                    hide_comment=True,
                    comment_expected_version=item.version,
                ),
            )
        assert (await service.get_own(actors.reader.principal, item.id)).status == "approved"
        assert (await service.reports(actors.editor.principal, False, "open", 20, 0))[
            0
        ].version == 1
        assert len(await service.comment_events(actors.editor.principal, item.id, 20, 0)) == 2
        assert len(await service.report_events(actors.editor.principal, report.id, 20, 0)) == 1


async def test_creation_failure_rolls_back_comment_audit_and_throttle(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with auth_db.service() as auth:
        auth.settings = auth.settings.model_copy(update={"comments_write_limit": 1})
        service = CommunityService(auth)
        original = service._record

        async def failing(*args: object, **kwargs: object) -> None:
            await original(*args, **kwargs)
            raise RuntimeError("Simulated comment failure")

        monkeypatch.setattr(service, "_record", failing)
        with pytest.raises(RuntimeError, match="Simulated comment"):
            await service.create(
                reporting_actors.reader.principal,
                article.id,
                CommentCreate(language="fr", body="Essai"),
            )
        assert await auth_db.connection.scalar(select(func.count()).select_from(Comment)) == 0
        assert await auth_db.connection.scalar(select(func.count()).select_from(CommentEvent)) == 0
        monkeypatch.setattr(service, "_record", original)
        await service.create(
            reporting_actors.reader.principal,
            article.id,
            CommentCreate(language="fr", body="Reessai"),
        )


async def test_rate_limit_separates_actions_preserves_delete_and_expires(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actor = reporting_actors.reader
    async with auth_db.service() as auth:
        auth.settings = auth.settings.model_copy(update={"comments_write_limit": 2})
        now = utcnow()
        auth.clock = lambda: now
        service = CommunityService(auth)
        first = await service.create(
            actor.principal, article.id, CommentCreate(language="fr", body="1")
        )
        second = await service.create(
            actor.principal, article.id, CommentCreate(language="fr", body="2")
        )
        with pytest.raises(RateLimited) as limited:
            await service.create(
                actor.principal, article.id, CommentCreate(language="fr", body="3")
            )
        assert limited.value.retry_after == 300
        first = await service.update(
            actor.principal, first.id, CommentUpdate(expected_version=first.version, body="Modifie")
        )
        await service.delete(
            actor.principal, second.id, CommentDelete(expected_version=second.version)
        )
        now += timedelta(seconds=301)
        third = await service.create(
            actor.principal, article.id, CommentCreate(language="fr", body="3")
        )
        assert third.version == 1


async def test_inactive_author_is_hidden_and_cannot_be_approved(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    actors = reporting_actors
    item = await visible(auth_db, actors, article)
    pending = await comment(auth_db, article, actors.reader)
    reply = await comment(
        auth_db, article, actors.other, parent_id=item.id, parent_version=item.version
    )
    reply = await moderate(auth_db, actors.editor, reply)
    await auth_db.connection.execute(
        update(User)
        .where(User.id == actors.reader.principal.user_id)
        .values(status=UserStatus.SUSPENDED)
    )
    with pytest.raises(CommunityError):
        await moderate(auth_db, actors.editor, pending)
    async with auth_db.factory() as session:
        service = PublicCommunityService(session)
        for identifier in (item.id, reply.id):
            with pytest.raises(CommunityNotFound):
                await service.get(identifier)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE community_comments SET author_display_name = 'Rewrite' WHERE id = :id",
        "UPDATE community_comments SET source_revision = source_revision + 1 WHERE id = :id",
        "UPDATE community_comments SET body = 'Rewrite' WHERE id = :id",
        "DELETE FROM community_comments WHERE id = :id",
        "UPDATE community_comment_events SET details = '{}'::jsonb WHERE comment_id = :id",
        "DELETE FROM community_comment_events WHERE comment_id = :id",
        "UPDATE community_reports SET reason = 'Rewrite' WHERE comment_id = :id",
        "DELETE FROM community_reports WHERE comment_id = :id",
        "UPDATE community_report_events SET details = '{}'::jsonb",
        "DELETE FROM community_report_events",
    ],
)
async def test_postgresql_preserves_origins_and_moderation_history(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
    sql: str,
) -> None:
    item = await visible(auth_db, reporting_actors, article)
    async with auth_db.service() as auth:
        await CommunityService(auth).report(
            reporting_actors.other.principal,
            item.id,
            ReportCreate(expected_version=item.version, category="other", reason="Motif"),
        )
    with pytest.raises(DBAPIError):
        async with auth_db.connection.begin_nested():
            await auth_db.connection.execute(text(sql), {"id": item.id})
    assert await auth_db.connection.scalar(select(func.count()).select_from(CommentReport)) == 1
    assert await auth_db.connection.scalar(select(func.count()).select_from(ReportEvent)) == 1


async def test_downgrade_refuses_to_destroy_comments_and_audit(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    await comment(auth_db, article, reporting_actors.reader)

    def check(sync_connection: object) -> None:
        module = (
            ScriptDirectory.from_config(Config("alembic.ini")).get_revision("0008_community").module
        )
        with Operations.context(MigrationContext.configure(sync_connection)):
            with pytest.raises(RuntimeError, match="must be preserved"):
                module.downgrade()

    await auth_db.connection.run_sync(check)
