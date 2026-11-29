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
from souplas.domains.identity.rbac import PermissionDenied
from souplas.domains.reporting.errors import ReportingError, ReportingInvalid, ReportingNotFound
from souplas.domains.reporting.service import ReportingService
from souplas.models.auth import AuthSession
from souplas.models.identity import Permission, Role, RolePermission, User, UserRole, UserStatus
from souplas.models.reporting import (
    Proposal,
    ProposalStatus,
    Report,
    ReportingAssignment,
    ReportingEvent,
    ReportRevision,
    ReportSource,
    ReportStatus,
)
from souplas.schemas.reporting import (
    AssignmentInput,
    ProposalDecision,
    ProposalInput,
    ProposalResponse,
    ProposalUpdate,
    ReportCreate,
    ReportResponse,
    ReportReview,
    ReportUpdate,
    SourceInput,
)


async def accepted_proposal(db: AuthDatabase, actors: ReportingActors) -> ProposalResponse:
    async with db.service() as auth:
        service = ReportingService(auth)
        subject = await service.create_proposal(
            actors.reporter.principal,
            ProposalInput(
                title="Acces a l'eau",
                summary="Enquete dans la commune",
                location="Port-au-Prince",
            ),
        )
        subject = await service.submit_proposal(
            actors.reporter.principal, subject.id, subject.version
        )
        return await service.decide_proposal(
            actors.editor.principal,
            subject.id,
            ProposalDecision(
                expected_version=subject.version,
                decision="accept",
                reporter_id=actors.reporter.principal.user_id,
            ),
        )


async def draft_report(db: AuthDatabase, actors: ReportingActors) -> ReportResponse:
    subject = await accepted_proposal(db, actors)
    async with db.service() as auth:
        return await ReportingService(auth).create_report(
            actors.reporter.principal,
            ReportCreate(
                proposal_id=subject.id,
                title="Rapport initial",
                body="Observations recueillies",
                sources=[SourceInput(label="Entretien sur place", notes="Notes originales")],
            ),
        )


async def test_report_workflow_preserves_every_content_and_status_revision(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    report = await draft_report(auth_db, actors)
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        report = await service.update_report(
            actors.reporter.principal,
            report.id,
            ReportUpdate(
                expected_version=1,
                title="Rapport complete",
                body="Observations et chiffres verifies",
                language="ht",
                sources=[SourceInput(label="Bulletin", url="https://example.org/bulletin")],
            ),
        )
        assert report.version == 2 and report.language == "ht"
        report = await service.submit_report(actors.reporter.principal, report.id, 2)
        assert report.status == ReportStatus.SUBMITTED and report.version == 3
        with pytest.raises(ReportingError):
            await service.update_report(
                actors.reporter.principal,
                report.id,
                ReportUpdate(
                    expected_version=3,
                    title="Interdit",
                    body="Interdit",
                ),
            )
        report = await service.review_report(
            actors.editor.principal,
            report.id,
            ReportReview(
                expected_version=3,
                decision="request_changes",
                reason="Preciser les dates",
            ),
        )
        assert report.status == ReportStatus.CHANGES_REQUESTED
        report = await service.update_report(
            actors.reporter.principal,
            report.id,
            ReportUpdate(
                expected_version=4,
                title="Rapport complete",
                body="Dates precisees",
                sources=[SourceInput(label="Bulletin", notes="Source verifiee")],
            ),
        )
        report = await service.submit_report(actors.reporter.principal, report.id, 5)
        report = await service.review_report(
            actors.editor.principal,
            report.id,
            ReportReview(
                expected_version=6,
                decision="accept",
            ),
        )
        assert report.status == ReportStatus.ACCEPTED and report.version == 7
        revisions = await service.revisions(actors.reporter.principal, report.id, 100, 0)
        assert [revision.version for revision in revisions] == list(range(1, 8))
        assert revisions[0].snapshot["body"] == "Observations recueillies"
        assert revisions[0].snapshot["sources"][0]["notes"] == "Notes originales"
        assert revisions[1].snapshot["sources"][0]["url"] == "https://example.org/bulletin"
        assert revisions[-1].snapshot["status"] == "accepted"
        events = await service.events(actors.editor.principal, report.proposal_id, 100, 0)
        assert any(event.details.get("reason") == "Preciser les dates" for event in events)
        assert {event.actor_id for event in events} == {
            actors.reporter.principal.user_id,
            actors.editor.principal.user_id,
        }
        with pytest.raises(ReportingError):
            await service.submit_report(actors.reporter.principal, report.id, 7)


async def test_reader_and_editor_cannot_propose_or_write_reports(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        for actor in (actors.reader, actors.editor):
            with pytest.raises(PermissionDenied):
                await service.create_proposal(
                    actor.principal, ProposalInput(title="Sujet", summary="X")
                )
            with pytest.raises(PermissionDenied):
                await service.create_report(
                    actor.principal,
                    ReportCreate(
                        proposal_id=uuid.uuid4(),
                        title="Rapport",
                        body="X",
                    ),
                )
        with pytest.raises(PermissionDenied):
            await service.list_proposals(actors.reader.principal, None, 20, 0)
        with pytest.raises(PermissionDenied):
            await service.list_reports(actors.reader.principal, None, 20, 0)
        for actor in (actors.reporter, actors.reader):
            with pytest.raises(PermissionDenied):
                await service.decide_proposal(
                    actor.principal,
                    uuid.uuid4(),
                    ProposalDecision(
                        expected_version=1,
                        decision="reject",
                        reason="X",
                    ),
                )
            with pytest.raises(PermissionDenied):
                await service.review_report(
                    actor.principal,
                    uuid.uuid4(),
                    ReportReview(
                        expected_version=1,
                        decision="accept",
                    ),
                )


async def test_ownership_filters_lists_details_and_history(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    report = await draft_report(auth_db, actors)
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        assert await service.list_proposals(actors.other.principal, None, 20, 0) == []
        assert await service.list_reports(actors.other.principal, None, 20, 0) == []
        for operation, object_id, args in (
            (service.get_proposal, report.proposal_id, ()),
            (service.get_report, report.id, ()),
            (service.revisions, report.id, (20, 0)),
            (service.assignments, report.proposal_id, ()),
            (service.events, report.proposal_id, (20, 0)),
        ):
            with pytest.raises(ReportingNotFound):
                await operation(actors.other.principal, object_id, *args)
        assert len(await service.list_proposals(actors.editor.principal, None, 20, 0)) == 1
        assert len(await service.list_reports(actors.admin.principal, None, 20, 0)) == 1
        with pytest.raises(ReportingNotFound):
            await service.update_proposal(
                actors.other.principal,
                report.proposal_id,
                ProposalUpdate(
                    expected_version=3,
                    title="Usurpation",
                    summary="X",
                ),
            )
        with pytest.raises(ReportingNotFound):
            await service.create_report(
                actors.other.principal,
                ReportCreate(
                    proposal_id=report.proposal_id,
                    title="Usurpation",
                    body="X",
                ),
            )


@pytest.mark.parametrize("role", ["reporter", "editor", "admin"])
async def test_reporting_permissions_work_without_totp_verification(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    role: str,
) -> None:
    actor = getattr(reporting_actors, role)
    await auth_db.connection.execute(
        update(AuthSession)
        .where(AuthSession.id == actor.principal.session_id)
        .values(mfa_verified=False)
    )
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        assert await service.list_proposals(actor.principal, None, 20, 0) == []
        if role == "reporter":
            proposal = await service.create_proposal(
                actor.principal, ProposalInput(title="X", summary="X")
            )
            assert proposal.title == "X"


@pytest.mark.parametrize("invalid", ["revoked", "expired", "suspended", "role_revoked"])
async def test_session_status_and_permissions_rechecked_for_each_operation(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    invalid: str,
) -> None:
    actor = reporting_actors.reporter
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        subject = await service.create_proposal(
            actor.principal, ProposalInput(title="X", summary="X")
        )
        if invalid == "role_revoked":
            await auth_db.connection.execute(
                update(UserRole)
                .where(UserRole.user_id == actor.principal.user_id)
                .values(revoked_at=utcnow())
            )
        elif invalid == "suspended":
            await auth_db.connection.execute(
                update(User)
                .where(User.id == actor.principal.user_id)
                .values(status=UserStatus.SUSPENDED)
            )
        else:
            values = (
                {"revoked_at": utcnow()}
                if invalid == "revoked"
                else {"access_expires_at": utcnow() - timedelta(seconds=1)}
            )
            await auth_db.connection.execute(
                update(AuthSession)
                .where(AuthSession.id == actor.principal.session_id)
                .values(**values)
            )
        with pytest.raises(PermissionDenied if invalid == "role_revoked" else AuthError):
            await service.submit_proposal(actor.principal, subject.id, subject.version)
    assert (
        await auth_db.connection.scalar(select(Proposal.status).where(Proposal.id == subject.id))
        == "draft"
    )


async def test_rejected_proposal_can_be_corrected_and_resubmitted(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        subject = await service.create_proposal(
            actors.reporter.principal, ProposalInput(title="X", summary="X")
        )
        subject = await service.submit_proposal(actors.reporter.principal, subject.id, 1)
        with pytest.raises(ReportingError):
            await service.update_proposal(
                actors.reporter.principal,
                subject.id,
                ProposalUpdate(
                    expected_version=2,
                    title="X",
                    summary="X",
                ),
            )
        subject = await service.decide_proposal(
            actors.editor.principal,
            subject.id,
            ProposalDecision(
                expected_version=2,
                decision="reject",
                reason="Sujet trop large",
            ),
        )
        with pytest.raises(ReportingError):
            await service.submit_proposal(actors.reporter.principal, subject.id, 3)
        subject = await service.update_proposal(
            actors.reporter.principal,
            subject.id,
            ProposalUpdate(
                expected_version=3,
                title="Sujet precis",
                summary="Commune precise",
            ),
        )
        assert subject.status == ProposalStatus.DRAFT and subject.version == 4
        subject = await service.submit_proposal(actors.reporter.principal, subject.id, 4)
        assert subject.status == ProposalStatus.SUBMITTED


@pytest.mark.parametrize(
    "invalid",
    [
        "missing_target",
        "reader_target",
        "suspended_target",
        "missing_reason",
        "reject_with_target",
        "past_due",
    ],
)
async def test_invalid_decision_rolls_back_status_assignment_and_audit(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    invalid: str,
) -> None:
    actors = reporting_actors
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        subject = await service.create_proposal(
            actors.reporter.principal, ProposalInput(title="X", summary="X")
        )
        subject = await service.submit_proposal(actors.reporter.principal, subject.id, 1)
        target = actors.reporter.principal.user_id
        data = ProposalDecision(expected_version=2, decision="accept", reporter_id=target)
        if invalid == "missing_target":
            data.reporter_id = uuid.uuid4()
        elif invalid == "reader_target":
            data.reporter_id = actors.reader.principal.user_id
        elif invalid == "suspended_target":
            await auth_db.connection.execute(
                update(User).where(User.id == target).values(status="suspended")
            )
        elif invalid == "missing_reason":
            data = ProposalDecision(expected_version=2, decision="reject")
        elif invalid == "reject_with_target":
            data = ProposalDecision(
                expected_version=2, decision="reject", reason="X", reporter_id=target
            )
        else:
            data.due_at = utcnow() - timedelta(days=1)
        with pytest.raises(ReportingInvalid):
            await service.decide_proposal(actors.editor.principal, subject.id, data)
    assert (
        await auth_db.connection.scalar(select(Proposal.status).where(Proposal.id == subject.id))
        == "submitted"
    )
    assert (
        await auth_db.connection.scalar(select(func.count()).select_from(ReportingAssignment)) == 0
    )
    assert await auth_db.connection.scalar(select(func.count()).select_from(ReportingEvent)) == 2


async def test_version_conflicts_and_duplicate_report_do_not_overwrite_data(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    report = await draft_report(auth_db, actors)
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        with pytest.raises(ReportingError):
            await service.update_report(
                actors.reporter.principal,
                report.id,
                ReportUpdate(
                    expected_version=9,
                    title="Ecrasement",
                    body="X",
                ),
            )
        with pytest.raises(ReportingError):
            await service.submit_report(actors.reporter.principal, report.id, 9)
        with pytest.raises(ReportingError):
            await service.reassign(
                actors.editor.principal,
                report.proposal_id,
                AssignmentInput(
                    expected_version=9,
                    reporter_id=actors.other.principal.user_id,
                ),
            )
        with pytest.raises(ReportingError):
            await service.create_report(
                actors.reporter.principal,
                ReportCreate(
                    proposal_id=report.proposal_id,
                    title="Doublon",
                    body="X",
                ),
            )
        unchanged = await service.get_report(actors.reporter.principal, report.id)
        assert unchanged.title == "Rapport initial" and unchanged.version == 1
        assert len(await service.revisions(actors.reporter.principal, report.id, 20, 0)) == 1


async def test_assignment_history_and_access_transfer_to_new_reporter(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    report = await draft_report(auth_db, actors)
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        subject = await service.reassign(
            actors.editor.principal,
            report.proposal_id,
            AssignmentInput(
                expected_version=3,
                reporter_id=actors.other.principal.user_id,
                due_at=utcnow() + timedelta(days=2),
            ),
        )
        assert subject.version == 4
        history = await service.assignments(actors.editor.principal, subject.id)
        assert len(history) == 2 and sum(row.revoked_at is None for row in history) == 1
        old = next(row for row in history if row.revoked_at is not None)
        assert old.revoked_by == actors.editor.principal.user_id
        assert (await service.get_proposal(actors.reporter.principal, subject.id)).id == subject.id
        with pytest.raises(ReportingNotFound):
            await service.get_report(actors.reporter.principal, report.id)
        with pytest.raises(ReportingNotFound):
            await service.update_report(
                actors.reporter.principal,
                report.id,
                ReportUpdate(
                    expected_version=1,
                    title="Interdit",
                    body="X",
                ),
            )
        updated = await service.update_report(
            actors.other.principal,
            report.id,
            ReportUpdate(
                expected_version=1,
                title="Repris",
                body="Nouvelles observations",
                sources=[SourceInput(label="Entretien")],
            ),
        )
        assert updated.created_by == actors.reporter.principal.user_id
        assert len(await service.revisions(actors.other.principal, report.id, 20, 0)) == 2
        await service.submit_report(actors.other.principal, report.id, 2)
        with pytest.raises(ReportingError):
            await service.reassign(
                actors.editor.principal,
                subject.id,
                AssignmentInput(
                    expected_version=4,
                    reporter_id=actors.reporter.principal.user_id,
                ),
            )


async def test_submit_requires_source_and_review_changes_requires_reason(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    report = await draft_report(auth_db, actors)
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        await service.update_report(
            actors.reporter.principal,
            report.id,
            ReportUpdate(
                expected_version=1,
                title="X",
                body="X",
            ),
        )
        with pytest.raises(ReportingInvalid):
            await service.submit_report(actors.reporter.principal, report.id, 2)
        await service.update_report(
            actors.reporter.principal,
            report.id,
            ReportUpdate(
                expected_version=2,
                title="X",
                body="X",
                sources=[SourceInput(label="Entretien")],
            ),
        )
        await service.submit_report(actors.reporter.principal, report.id, 3)
        with pytest.raises(ReportingInvalid):
            await service.review_report(
                actors.editor.principal,
                report.id,
                ReportReview(
                    expected_version=4,
                    decision="request_changes",
                ),
            )


async def test_no_self_approval_for_subject_or_report(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        subject = await service.create_proposal(
            actors.admin.principal, ProposalInput(title="X", summary="X")
        )
        await service.submit_proposal(actors.admin.principal, subject.id, 1)
        with pytest.raises(PermissionDenied):
            await service.decide_proposal(
                actors.admin.principal,
                subject.id,
                ProposalDecision(
                    expected_version=2,
                    decision="accept",
                    reporter_id=actors.admin.principal.user_id,
                ),
            )
        await service.decide_proposal(
            actors.editor.principal,
            subject.id,
            ProposalDecision(
                expected_version=2,
                decision="accept",
                reporter_id=actors.admin.principal.user_id,
            ),
        )
        report = await service.create_report(
            actors.admin.principal,
            ReportCreate(
                proposal_id=subject.id,
                title="X",
                body="X",
                sources=[SourceInput(label="Entretien")],
            ),
        )
        await service.submit_report(actors.admin.principal, report.id, 1)
        with pytest.raises(PermissionDenied):
            await service.review_report(
                actors.admin.principal,
                report.id,
                ReportReview(
                    expected_version=2,
                    decision="accept",
                ),
            )


async def test_super_admin_can_approve_own_subject_and_report_with_audit(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actor = reporting_actors.admin.principal
    await auth_db.grant_super_admin(actor.user_id)
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        subject = await service.create_proposal(actor, ProposalInput(title="X", summary="X"))
        subject = await service.submit_proposal(actor, subject.id, subject.version)
        subject = await service.decide_proposal(
            actor, subject.id,
            ProposalDecision(
                expected_version=subject.version,
                decision="accept",
                reporter_id=actor.user_id,
            ),
        )
        report = await service.create_report(
            actor,
            ReportCreate(
                proposal_id=subject.id,
                title="X",
                body="X",
                sources=[SourceInput(label="Entretien")],
            ),
        )
        report = await service.submit_report(actor, report.id, report.version)
        report = await service.review_report(
            actor, report.id, ReportReview(expected_version=report.version, decision="accept")
        )
        assert report.status == "accepted"
    events = (await auth_db.connection.execute(
        select(ReportingEvent.action, ReportingEvent.details).where(
            ReportingEvent.action.in_(("proposal.accepted", "report.accepted"))
        )
    )).all()
    assert len(events) == 2
    assert all(details["super_admin_override"] is True for _, details in events)


async def test_audit_and_revisions_are_immutable_in_postgresql(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    report = await draft_report(auth_db, reporting_actors)
    for statement in (
        delete(ReportingEvent),
        update(ReportingEvent).values(action="tampered"),
        delete(ReportRevision),
        update(ReportRevision).values(snapshot={}),
    ):
        with pytest.raises(DBAPIError, match="Reporting history is immutable"):
            async with auth_db.connection.begin_nested():
                await auth_db.connection.execute(statement)
    assert await auth_db.connection.scalar(select(func.count()).select_from(ReportRevision)) == 1
    assert await auth_db.connection.scalar(select(Report.id)) == report.id


async def test_database_constraints_and_foreign_keys(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    report = await draft_report(auth_db, reporting_actors)
    for statement in (
        update(Report).values(status="published"),
        update(Report).values(language="es"),
        update(Report).values(version=0),
        update(ReportSource).values(report_id=uuid.uuid4()),
        ReportingAssignment.__table__.insert().values(
            id=uuid.uuid4(),
            proposal_id=report.proposal_id,
            reporter_id=reporting_actors.other.principal.user_id,
            assigned_by=reporting_actors.editor.principal.user_id,
        ),
    ):
        with pytest.raises(IntegrityError):
            async with auth_db.connection.begin_nested():
                await auth_db.connection.execute(statement)


async def test_failure_after_source_replacement_rolls_back_content_history_and_audit(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actors = reporting_actors
    report = await draft_report(auth_db, actors)
    async with auth_db.service() as auth:
        service = ReportingService(auth)

        async def fail_snapshot(*args: object) -> None:
            await auth.session.flush()
            raise RuntimeError("Simulated snapshot failure")

        monkeypatch.setattr(service, "_snapshot", fail_snapshot)
        with pytest.raises(RuntimeError, match="snapshot failure"):
            await service.update_report(
                actors.reporter.principal,
                report.id,
                ReportUpdate(
                    expected_version=1,
                    title="Change",
                    body="Change",
                    sources=[],
                ),
            )
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        original = await service.get_report(actors.reporter.principal, report.id)
        assert original.title == "Rapport initial" and original.version == 1
        assert original.sources[0].notes == "Notes originales"
        assert len(await service.revisions(actors.reporter.principal, report.id, 20, 0)) == 1
        assert len(await service.events(actors.editor.principal, report.proposal_id, 20, 0)) == 5


async def test_migration_refuses_data_loss_and_seeding_preserves_grants(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    await draft_report(auth_db, reporting_actors)
    permission_id = await auth_db.connection.scalar(
        select(Permission.id).where(Permission.code == "reporting.review")
    )
    reader_role = await auth_db.connection.scalar(select(Role.id).where(Role.code == "reader"))
    await auth_db.connection.execute(
        RolePermission.__table__.insert().values(
            role_id=reader_role,
            permission_id=permission_id,
        )
    )
    await auth_db.connection.execute(
        update(Permission)
        .where(Permission.id == permission_id)
        .values(
            description="Custom description",
        )
    )
    before = await auth_db.connection.scalar(select(func.count()).select_from(RolePermission))

    def migration_checks(connection: Connection) -> None:
        revision = ScriptDirectory.from_config(Config("alembic.ini")).get_revision(
            "0004_reporters_reports"
        )
        assert revision is not None
        with Operations.context(MigrationContext.configure(connection)):
            revision.module.seed_permissions()
            revision.module.seed_permissions()
            with pytest.raises(RuntimeError, match="must be preserved"):
                revision.module.downgrade()

    await auth_db.connection.run_sync(migration_checks)
    assert (
        await auth_db.connection.scalar(select(func.count()).select_from(RolePermission)) == before
    )
    assert (
        await auth_db.connection.scalar(
            select(Permission.description).where(Permission.id == permission_id)
        )
        == "Custom description"
    )
    assert await auth_db.connection.scalar(select(func.count()).select_from(ReportRevision)) == 1


async def test_pagination_and_status_filters(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
) -> None:
    actors = reporting_actors
    subject = await accepted_proposal(auth_db, actors)
    async with auth_db.service() as auth:
        service = ReportingService(auth)
        await service.create_proposal(
            actors.reporter.principal, ProposalInput(title="Second", summary="X")
        )
        assert [
            row.id
            for row in await service.list_proposals(
                actors.reporter.principal, ProposalStatus.ACCEPTED, 20, 0
            )
        ] == [subject.id]
        first = await service.list_proposals(actors.editor.principal, None, 1, 0)
        second = await service.list_proposals(actors.editor.principal, None, 1, 1)
        assert len(first) == len(second) == 1 and first[0].id != second[0].id
        assert (
            await service.list_reports(actors.editor.principal, ReportStatus.SUBMITTED, 20, 0) == []
        )
