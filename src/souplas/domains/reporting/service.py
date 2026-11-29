import uuid
from typing import Any

from sqlalchemy import delete, exists, func, select

from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.identity.rbac import PermissionCode as P
from souplas.domains.identity.rbac import PermissionDenied, has_permission
from souplas.domains.reporting.errors import ReportingError, ReportingInvalid, ReportingNotFound
from souplas.models.identity import (
    Permission,
    RolePermission,
    User,
    UserProfile,
    UserRole,
    UserStatus,
)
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
    AssignmentResponse,
    EventResponse,
    ProposalDecision,
    ProposalInput,
    ProposalResponse,
    ProposalUpdate,
    ReportCreate,
    ReporterResponse,
    ReportInput,
    ReportResponse,
    ReportReview,
    ReportSummary,
    ReportUpdate,
    RevisionResponse,
    SourceResponse,
)


class ReportingService:
    def __init__(self, auth: AuthService) -> None:
        self.auth = auth
        self.session = auth.session

    async def reporters(
        self, principal: Principal, limit: int, offset: int
    ) -> list[ReporterResponse]:
        async with self.session.begin():
            await self._lock_users(principal)
            await self.auth.authorize(principal, P.REPORTING_MANAGE)
            eligible = (
                select(UserRole.user_id)
                .join(RolePermission, RolePermission.role_id == UserRole.role_id)
                .join(Permission, Permission.id == RolePermission.permission_id)
                .where(UserRole.revoked_at.is_(None), Permission.code == P.REPORTING_WRITE_OWN)
            )
            display_name = func.coalesce(UserProfile.display_name, "")
            rows = await self.session.execute(
                select(User.id, display_name)
                .outerjoin(UserProfile, UserProfile.user_id == User.id)
                .where(
                    User.id.in_(eligible),
                    User.status == UserStatus.ACTIVE,
                    User.deleted_at.is_(None),
                )
                .order_by(display_name, User.id)
                .limit(limit)
                .offset(offset)
            )
            return [ReporterResponse(user_id=row[0], display_name=row[1]) for row in rows]

    async def _lock_users(self, principal: Principal, target: uuid.UUID | None = None) -> None:
        # Same stable user lock order as RBAC; role/session changes serialize with writes.
        ids = {principal.user_id}
        if target is not None:
            ids.add(target)
        await self.session.scalars(
            select(User.id).where(User.id.in_(ids)).order_by(User.id).with_for_update()
        )

    async def _read_access(self, principal: Principal) -> bool:
        all_rows = await has_permission(self.session, principal.user_id, P.REPORTING_READ_ALL)
        await self.auth.authorize(
            principal, P.REPORTING_READ_ALL if all_rows else P.REPORTING_READ_OWN
        )
        return all_rows

    def _assigned(self, principal: Principal, proposal_id: Any) -> Any:
        return exists().where(
            ReportingAssignment.proposal_id == proposal_id,
            ReportingAssignment.reporter_id == principal.user_id,
            ReportingAssignment.revoked_at.is_(None),
        )

    async def _proposal(self, proposal_id: uuid.UUID) -> Proposal:
        proposal = await self.session.scalar(
            select(Proposal).where(Proposal.id == proposal_id).with_for_update()
        )
        if proposal is None:
            raise ReportingNotFound()
        return proposal

    async def _assignment(self, proposal_id: uuid.UUID) -> ReportingAssignment | None:
        return await self.session.scalar(
            select(ReportingAssignment).where(
                ReportingAssignment.proposal_id == proposal_id,
                ReportingAssignment.revoked_at.is_(None),
            )
        )

    @staticmethod
    def _version(actual: int, expected: int) -> None:
        if actual != expected:
            raise ReportingError()

    def _event(
        self, principal: Principal, proposal_id: uuid.UUID, action: str, **details: Any
    ) -> None:
        self.session.add(
            ReportingEvent(
                proposal_id=proposal_id,
                actor_id=principal.user_id,
                action=action,
                details=details,
                occurred_at=self.auth.clock(),
            )
        )

    async def _visible_proposal(self, principal: Principal, proposal: Proposal) -> None:
        if await self._read_access(principal):
            return
        assignment = await self._assignment(proposal.id)
        if proposal.author_id != principal.user_id and (
            assignment is None or assignment.reporter_id != principal.user_id
        ):
            raise ReportingNotFound()

    async def list_proposals(
        self, principal: Principal, status: ProposalStatus | None, limit: int, offset: int
    ) -> list[ProposalResponse]:
        async with self.session.begin():
            await self._lock_users(principal)
            all_rows = await self._read_access(principal)
            query = select(Proposal)
            if not all_rows:
                query = query.where(
                    (Proposal.author_id == principal.user_id)
                    | self._assigned(principal, Proposal.id)
                )
            if status is not None:
                query = query.where(Proposal.status == status)
            rows = await self.session.scalars(
                query.order_by(Proposal.created_at.desc(), Proposal.id.desc())
                .limit(limit)
                .offset(offset)
            )
            return [ProposalResponse.model_validate(row) for row in rows]

    async def get_proposal(self, principal: Principal, proposal_id: uuid.UUID) -> ProposalResponse:
        async with self.session.begin():
            await self._lock_users(principal)
            await self._read_access(principal)
            proposal = await self._proposal(proposal_id)
            await self._visible_proposal(principal, proposal)
            return ProposalResponse.model_validate(proposal)

    async def create_proposal(self, principal: Principal, data: ProposalInput) -> ProposalResponse:
        async with self.session.begin():
            await self._lock_users(principal)
            await self.auth.authorize(principal, P.REPORTING_PROPOSE)
            proposal = Proposal(author_id=principal.user_id, **data.model_dump())
            self.session.add(proposal)
            await self.session.flush()
            self._event(principal, proposal.id, "proposal.created", version=proposal.version)
            return ProposalResponse.model_validate(proposal)

    async def update_proposal(
        self, principal: Principal, proposal_id: uuid.UUID, data: ProposalUpdate
    ) -> ProposalResponse:
        async with self.session.begin():
            await self._lock_users(principal)
            await self.auth.authorize(principal, P.REPORTING_PROPOSE)
            proposal = await self._proposal(proposal_id)
            if proposal.author_id != principal.user_id:
                raise ReportingNotFound()
            self._version(proposal.version, data.expected_version)
            if proposal.status not in (ProposalStatus.DRAFT, ProposalStatus.REJECTED):
                raise ReportingError()
            proposal.title, proposal.summary, proposal.location = (
                data.title,
                data.summary,
                data.location,
            )
            proposal.status = ProposalStatus.DRAFT
            proposal.version += 1
            self._event(principal, proposal.id, "proposal.updated", version=proposal.version)
            await self.session.flush()
            return ProposalResponse.model_validate(proposal)

    async def submit_proposal(
        self, principal: Principal, proposal_id: uuid.UUID, expected_version: int
    ) -> ProposalResponse:
        async with self.session.begin():
            await self._lock_users(principal)
            await self.auth.authorize(principal, P.REPORTING_PROPOSE)
            proposal = await self._proposal(proposal_id)
            if proposal.author_id != principal.user_id:
                raise ReportingNotFound()
            self._version(proposal.version, expected_version)
            if proposal.status != ProposalStatus.DRAFT:
                raise ReportingError()
            proposal.status = ProposalStatus.SUBMITTED
            proposal.version += 1
            self._event(principal, proposal.id, "proposal.submitted", version=proposal.version)
            await self.session.flush()
            return ProposalResponse.model_validate(proposal)

    async def _assign(
        self, principal: Principal, proposal: Proposal, data: AssignmentInput
    ) -> None:
        user = await self.session.get(User, data.reporter_id, populate_existing=True)
        if (
            user is None
            or user.status != UserStatus.ACTIVE
            or user.deleted_at is not None
            or not await has_permission(self.session, user.id, P.REPORTING_WRITE_OWN)
        ):
            raise ReportingInvalid()
        if data.due_at is not None and data.due_at <= self.auth.clock():
            raise ReportingInvalid()
        previous = await self._assignment(proposal.id)
        if previous is not None:
            if previous.reporter_id == data.reporter_id:
                raise ReportingError()
            previous.revoked_at, previous.revoked_by = self.auth.clock(), principal.user_id
            await self.session.flush()
        self.session.add(
            ReportingAssignment(
                proposal_id=proposal.id,
                reporter_id=data.reporter_id,
                assigned_by=principal.user_id,
                assigned_at=self.auth.clock(),
                due_at=data.due_at,
            )
        )
        self._event(
            principal,
            proposal.id,
            "assignment.created",
            reporter_id=str(data.reporter_id),
            previous_reporter_id=str(previous.reporter_id) if previous is not None else None,
        )

    async def decide_proposal(
        self, principal: Principal, proposal_id: uuid.UUID, data: ProposalDecision
    ) -> ProposalResponse:
        async with self.session.begin():
            await self._lock_users(principal, data.reporter_id)
            await self.auth.authorize(principal, P.REPORTING_MANAGE)
            proposal = await self._proposal(proposal_id)
            self._version(proposal.version, data.expected_version)
            self_review = proposal.author_id == principal.user_id
            if self_review and not await has_permission(
                self.session, principal.user_id, P.SUPER_ADMIN_MANAGE
            ):
                raise PermissionDenied()
            if proposal.status != ProposalStatus.SUBMITTED:
                raise ReportingError()
            if data.decision == "accept":
                if data.reporter_id is None:
                    raise ReportingInvalid()
                await self._assign(
                    principal,
                    proposal,
                    AssignmentInput(
                        expected_version=data.expected_version,
                        reporter_id=data.reporter_id,
                        due_at=data.due_at,
                    ),
                )
                proposal.status = ProposalStatus.ACCEPTED
            else:
                if data.reason is None or data.reporter_id is not None or data.due_at is not None:
                    raise ReportingInvalid()
                proposal.status = ProposalStatus.REJECTED
            proposal.version += 1
            self._event(
                principal,
                proposal.id,
                "proposal." + proposal.status,
                version=proposal.version,
                reason=data.reason,
                **({"super_admin_override": True} if self_review else {}),
            )
            await self.session.flush()
            return ProposalResponse.model_validate(proposal)

    async def reassign(
        self, principal: Principal, proposal_id: uuid.UUID, data: AssignmentInput
    ) -> ProposalResponse:
        async with self.session.begin():
            await self._lock_users(principal, data.reporter_id)
            await self.auth.authorize(principal, P.REPORTING_MANAGE)
            proposal = await self._proposal(proposal_id)
            self._version(proposal.version, data.expected_version)
            report = await self.session.scalar(
                select(Report).where(Report.proposal_id == proposal.id)
            )
            if proposal.status != ProposalStatus.ACCEPTED or (
                report is not None
                and report.status in (ReportStatus.SUBMITTED, ReportStatus.ACCEPTED)
            ):
                raise ReportingError()
            await self._assign(principal, proposal, data)
            proposal.version += 1
            await self.session.flush()
            return ProposalResponse.model_validate(proposal)

    async def assignments(
        self, principal: Principal, proposal_id: uuid.UUID
    ) -> list[AssignmentResponse]:
        async with self.session.begin():
            await self._lock_users(principal)
            await self._read_access(principal)
            proposal = await self._proposal(proposal_id)
            await self._visible_proposal(principal, proposal)
            rows = await self.session.scalars(
                select(ReportingAssignment)
                .where(ReportingAssignment.proposal_id == proposal.id)
                .order_by(ReportingAssignment.assigned_at, ReportingAssignment.id)
            )
            return [AssignmentResponse.model_validate(row) for row in rows]

    async def events(
        self, principal: Principal, proposal_id: uuid.UUID, limit: int, offset: int
    ) -> list[EventResponse]:
        async with self.session.begin():
            await self._lock_users(principal)
            await self._read_access(principal)
            proposal = await self._proposal(proposal_id)
            await self._visible_proposal(principal, proposal)
            rows = await self.session.scalars(
                select(ReportingEvent)
                .where(ReportingEvent.proposal_id == proposal.id)
                .order_by(ReportingEvent.occurred_at, ReportingEvent.id)
                .limit(limit)
                .offset(offset)
            )
            return [EventResponse.model_validate(row) for row in rows]

    async def _report(self, report_id: uuid.UUID) -> Report:
        # Every report operation locks its proposal before its report (including reassignments).
        proposal_id = await self.session.scalar(
            select(Report.proposal_id).where(Report.id == report_id)
        )
        if proposal_id is None:
            raise ReportingNotFound()
        await self._proposal(proposal_id)
        report = await self.session.scalar(
            select(Report).where(Report.id == report_id).with_for_update()
        )
        if report is None:
            raise ReportingNotFound()
        return report

    async def _own_report(self, principal: Principal, report: Report) -> None:
        assignment = await self._assignment(report.proposal_id)
        if assignment is None or assignment.reporter_id != principal.user_id:
            raise ReportingNotFound()

    async def _visible_report(self, principal: Principal, report: Report) -> None:
        if not await self._read_access(principal):
            await self._own_report(principal, report)

    async def _response(self, report: Report) -> ReportResponse:
        sources = await self.session.scalars(
            select(ReportSource)
            .where(ReportSource.report_id == report.id)
            .order_by(ReportSource.position)
        )
        return ReportResponse(
            **ReportSummary.model_validate(report).model_dump(),
            body=report.body,
            sources=[SourceResponse.model_validate(source) for source in sources],
        )

    async def _snapshot(self, principal: Principal, report: Report) -> ReportResponse:
        await self.session.flush()
        response = await self._response(report)
        self.session.add(
            ReportRevision(
                report_id=report.id,
                version=report.version,
                actor_id=principal.user_id,
                snapshot=response.model_dump(mode="json"),
                created_at=self.auth.clock(),
            )
        )
        return response

    async def _sources(self, report: Report, data: ReportInput) -> None:
        await self.session.execute(delete(ReportSource).where(ReportSource.report_id == report.id))
        self.session.add_all(
            [
                ReportSource(
                    report_id=report.id,
                    position=position,
                    label=source.label,
                    url=str(source.url) if source.url is not None else None,
                    notes=source.notes,
                )
                for position, source in enumerate(data.sources)
            ]
        )

    async def list_reports(
        self, principal: Principal, status: ReportStatus | None, limit: int, offset: int
    ) -> list[ReportSummary]:
        async with self.session.begin():
            await self._lock_users(principal)
            all_rows = await self._read_access(principal)
            query = select(Report)
            if not all_rows:
                query = query.where(self._assigned(principal, Report.proposal_id))
            if status is not None:
                query = query.where(Report.status == status)
            rows = await self.session.scalars(
                query.order_by(Report.created_at.desc(), Report.id.desc())
                .limit(limit)
                .offset(offset)
            )
            return [ReportSummary.model_validate(row) for row in rows]

    async def get_report(self, principal: Principal, report_id: uuid.UUID) -> ReportResponse:
        async with self.session.begin():
            await self._lock_users(principal)
            await self._read_access(principal)
            report = await self._report(report_id)
            await self._visible_report(principal, report)
            return await self._response(report)

    async def create_report(self, principal: Principal, data: ReportCreate) -> ReportResponse:
        async with self.session.begin():
            await self._lock_users(principal)
            await self.auth.authorize(principal, P.REPORTING_WRITE_OWN)
            proposal = await self._proposal(data.proposal_id)
            assignment = await self._assignment(proposal.id)
            if assignment is None or assignment.reporter_id != principal.user_id:
                raise ReportingNotFound()
            if (
                proposal.status != ProposalStatus.ACCEPTED
                or await self.session.scalar(
                    select(Report.id).where(Report.proposal_id == proposal.id)
                )
                is not None
            ):
                raise ReportingError()
            report = Report(
                proposal_id=proposal.id,
                created_by=principal.user_id,
                title=data.title,
                body=data.body,
                language=data.language,
            )
            self.session.add(report)
            await self.session.flush()
            await self._sources(report, data)
            self._event(
                principal, proposal.id, "report.created", report_id=str(report.id), version=1
            )
            return await self._snapshot(principal, report)

    async def update_report(
        self, principal: Principal, report_id: uuid.UUID, data: ReportUpdate
    ) -> ReportResponse:
        async with self.session.begin():
            await self._lock_users(principal)
            await self.auth.authorize(principal, P.REPORTING_WRITE_OWN)
            report = await self._report(report_id)
            await self._own_report(principal, report)
            self._version(report.version, data.expected_version)
            if report.status not in (ReportStatus.DRAFT, ReportStatus.CHANGES_REQUESTED):
                raise ReportingError()
            report.title, report.body, report.language = data.title, data.body, data.language
            report.version += 1
            await self._sources(report, data)
            self._event(
                principal,
                report.proposal_id,
                "report.updated",
                report_id=str(report.id),
                version=report.version,
            )
            return await self._snapshot(principal, report)

    async def submit_report(
        self, principal: Principal, report_id: uuid.UUID, expected_version: int
    ) -> ReportResponse:
        async with self.session.begin():
            await self._lock_users(principal)
            await self.auth.authorize(principal, P.REPORTING_WRITE_OWN)
            report = await self._report(report_id)
            await self._own_report(principal, report)
            self._version(report.version, expected_version)
            if report.status not in (ReportStatus.DRAFT, ReportStatus.CHANGES_REQUESTED):
                raise ReportingError()
            if (
                await self.session.scalar(
                    select(ReportSource.id).where(ReportSource.report_id == report.id).limit(1)
                )
                is None
            ):
                raise ReportingInvalid()
            report.status = ReportStatus.SUBMITTED
            report.version += 1
            self._event(
                principal,
                report.proposal_id,
                "report.submitted",
                report_id=str(report.id),
                version=report.version,
            )
            return await self._snapshot(principal, report)

    async def review_report(
        self, principal: Principal, report_id: uuid.UUID, data: ReportReview
    ) -> ReportResponse:
        async with self.session.begin():
            await self._lock_users(principal)
            await self.auth.authorize(principal, P.REPORTING_REVIEW)
            report = await self._report(report_id)
            assignment = await self._assignment(report.proposal_id)
            self_review = report.created_by == principal.user_id or (
                assignment is not None and assignment.reporter_id == principal.user_id
            )
            if self_review and not await has_permission(
                self.session, principal.user_id, P.SUPER_ADMIN_MANAGE
            ):
                raise PermissionDenied()
            self._version(report.version, data.expected_version)
            if report.status != ReportStatus.SUBMITTED:
                raise ReportingError()
            if data.decision == "request_changes" and data.reason is None:
                raise ReportingInvalid()
            report.status = (
                ReportStatus.ACCEPTED
                if data.decision == "accept"
                else ReportStatus.CHANGES_REQUESTED
            )
            report.version += 1
            self._event(
                principal,
                report.proposal_id,
                "report." + report.status,
                report_id=str(report.id),
                version=report.version,
                reason=data.reason,
                **({"super_admin_override": True} if self_review else {}),
            )
            return await self._snapshot(principal, report)

    async def revisions(
        self, principal: Principal, report_id: uuid.UUID, limit: int, offset: int
    ) -> list[RevisionResponse]:
        async with self.session.begin():
            await self._lock_users(principal)
            await self._read_access(principal)
            report = await self._report(report_id)
            await self._visible_report(principal, report)
            rows = await self.session.scalars(
                select(ReportRevision)
                .where(ReportRevision.report_id == report.id)
                .order_by(ReportRevision.version)
                .limit(limit)
                .offset(offset)
            )
            return [RevisionResponse.model_validate(row) for row in rows]
