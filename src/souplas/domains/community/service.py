import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

from sqlalchemy import case, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from souplas.domains.auth.errors import RateLimited
from souplas.domains.auth.security import token_hash
from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.community.errors import (
    CommunityError,
    CommunityNotFound,
    CommunityVersionConflict,
    DuplicateReport,
)
from souplas.domains.community.public import live_revision, visible_comments
from souplas.domains.identity.rbac import PermissionCode as P
from souplas.domains.identity.rbac import PermissionDenied
from souplas.models.auth import AuthThrottle
from souplas.models.community import Comment, CommentEvent, CommentReport, ReportEvent
from souplas.models.editorial import Publication
from souplas.models.identity import User, UserProfile, UserStatus
from souplas.schemas.community import (
    CommentCreate,
    CommentDelete,
    CommentModeration,
    CommentResponse,
    CommentStatus,
    CommentUpdate,
    CommunityEventResponse,
    Language,
    ReportCreate,
    ReportResolve,
    ReportResponse,
    ReportStatus,
)


class CommunityService:
    def __init__(self, auth: AuthService) -> None:
        self.auth = auth
        self.session = auth.session

    @asynccontextmanager
    async def _transaction(
        self, principal: Principal, permission: str, throttle: str | None = None
    ) -> AsyncIterator[None]:
        try:
            async with self.session.begin():
                await self.session.scalar(
                    select(User.id).where(User.id == principal.user_id).with_for_update()
                )
                await self.auth.authorize(principal, permission)
                if throttle is not None:
                    await self._throttle(principal, throttle)
                yield
        except IntegrityError as exc:
            constraint = getattr(getattr(exc.orig, "__cause__", None), "constraint_name", None)
            if constraint == "uq_community_reports_author_version":
                raise DuplicateReport() from exc
            raise

    async def _throttle(self, principal: Principal, action: str) -> None:
        now = self.auth.clock()
        seconds = self.auth.settings.comments_limit_seconds
        expired = AuthThrottle.window_started_at <= now - timedelta(seconds=seconds)
        attempts = await self.session.scalar(
            insert(AuthThrottle)
            .values(
                key_hash=token_hash(f"community:{action}:{principal.user_id}"),
                window_started_at=now,
                attempts=1,
            )
            .on_conflict_do_update(
                index_elements=[AuthThrottle.key_hash],
                set_={
                    "window_started_at": case((expired, now), else_=AuthThrottle.window_started_at),
                    "attempts": case((expired, 1), else_=AuthThrottle.attempts + 1),
                },
            )
            .returning(AuthThrottle.attempts)
        )
        if attempts is None or attempts > self.auth.settings.comments_write_limit:
            raise RateLimited(seconds)

    async def _publication(self, publication_id: uuid.UUID) -> None:
        if (
            await self.session.scalar(
                select(Publication.id).where(Publication.id == publication_id).with_for_update()
            )
            is None
        ):
            raise CommunityNotFound()

    async def _comment(self, comment_id: uuid.UUID) -> Comment:
        publication_id = await self.session.scalar(
            select(Comment.publication_id).where(Comment.id == comment_id)
        )
        if publication_id is None:
            raise CommunityNotFound()
        # Always account -> publication -> comment -> report; replies share the publication lock.
        await self._publication(publication_id)
        comment = await self.session.scalar(
            select(Comment).where(Comment.id == comment_id).with_for_update()
        )
        if comment is None:
            raise CommunityNotFound()
        return comment

    @staticmethod
    def _version(entity: Comment | CommentReport, expected: int) -> None:
        if entity.version != expected:
            raise CommunityVersionConflict()

    @staticmethod
    def _own(comment: Comment, principal: Principal) -> None:
        if comment.author_id != principal.user_id:
            raise CommunityNotFound()

    async def _visible(self, comment: Comment) -> None:
        if await self.session.scalar(visible_comments().where(Comment.id == comment.id)) is None:
            raise CommunityNotFound()

    async def _record(
        self, principal: Principal, comment: Comment, action: str, **details: Any
    ) -> CommentResponse:
        await self.session.flush()
        response = CommentResponse.model_validate(comment)
        self.session.add(
            CommentEvent(
                comment_id=comment.id,
                version=comment.version,
                actor_id=principal.user_id,
                action=action,
                occurred_at=self.auth.clock(),
                details={**details, "snapshot": response.model_dump(mode="json")},
            )
        )
        await self.session.flush()
        return response

    async def _record_report(
        self, principal: Principal, report: CommentReport, action: str, **details: Any
    ) -> ReportResponse:
        await self.session.flush()
        response = ReportResponse.model_validate(report)
        self.session.add(
            ReportEvent(
                report_id=report.id,
                version=report.version,
                actor_id=principal.user_id,
                action=action,
                occurred_at=self.auth.clock(),
                details={**details, "snapshot": response.model_dump(mode="json")},
            )
        )
        await self.session.flush()
        return response

    async def create(
        self, principal: Principal, publication_id: uuid.UUID, data: CommentCreate
    ) -> CommentResponse:
        async with self._transaction(principal, P.COMMENTS_CREATE, "create"):
            await self._publication(publication_id)
            revision = await live_revision(self.session, publication_id, data.language)
            if data.parent_id is not None:
                parent = await self.session.scalar(
                    select(Comment)
                    .where(
                        Comment.id == data.parent_id,
                        Comment.publication_id == publication_id,
                        Comment.language == data.language,
                    )
                    .with_for_update()
                )
                if parent is None:
                    raise CommunityNotFound()
                await self._visible(parent)
                self._version(parent, data.parent_version or 0)
                if parent.parent_id is not None:
                    raise CommunityError()
            name = await self.session.scalar(
                select(UserProfile.display_name).where(UserProfile.user_id == principal.user_id)
            )
            if name is None:
                raise CommunityError()
            comment = Comment(
                publication_id=publication_id,
                source_revision=revision,
                author_id=principal.user_id,
                author_display_name=name,
                **data.model_dump(),
            )
            self.session.add(comment)
            return await self._record(principal, comment, "comment.created")

    async def get_own(self, principal: Principal, comment_id: uuid.UUID) -> CommentResponse:
        async with self._transaction(principal, P.COMMENTS_READ_OWN):
            comment = await self._comment(comment_id)
            self._own(comment, principal)
            return CommentResponse.model_validate(comment)

    async def own_comments(
        self, principal: Principal, status: CommentStatus | None, limit: int, offset: int
    ) -> list[CommentResponse]:
        async with self._transaction(principal, P.COMMENTS_READ_OWN):
            query = select(Comment).where(Comment.author_id == principal.user_id)
            if status is not None:
                query = query.where(Comment.status == status)
            rows = await self.session.scalars(
                query.order_by(Comment.created_at.desc(), Comment.id).limit(limit).offset(offset)
            )
            return [CommentResponse.model_validate(row) for row in rows]

    async def update(
        self, principal: Principal, comment_id: uuid.UUID, data: CommentUpdate
    ) -> CommentResponse:
        async with self._transaction(principal, P.COMMENTS_UPDATE_OWN, "update"):
            comment = await self._comment(comment_id)
            self._own(comment, principal)
            self._version(comment, data.expected_version)
            if comment.status == "deleted":
                raise CommunityError()
            await live_revision(self.session, comment.publication_id, comment.language)
            comment.body = data.body
            comment.status = "pending"
            comment.moderated_by = None
            comment.moderated_at = None
            comment.moderation_reason = None
            comment.version += 1
            return await self._record(principal, comment, "comment.updated")

    async def delete(
        self, principal: Principal, comment_id: uuid.UUID, data: CommentDelete
    ) -> CommentResponse:
        async with self._transaction(principal, P.COMMENTS_DELETE_OWN):
            comment = await self._comment(comment_id)
            self._own(comment, principal)
            self._version(comment, data.expected_version)
            if comment.status == "deleted":
                raise CommunityError()
            comment.status = "deleted"
            comment.version += 1
            return await self._record(principal, comment, "comment.deleted", reason=data.reason)

    async def _moderate(
        self, principal: Principal, comment: Comment, data: CommentModeration
    ) -> CommentResponse:
        self._version(comment, data.expected_version)
        if principal.user_id == comment.author_id:
            raise PermissionDenied()
        allowed = {
            "approve": ("pending", "rejected", "hidden"),
            "reject": ("pending",),
            "hide": ("approved",),
        }
        if comment.status not in allowed[data.decision]:
            raise CommunityError()
        if data.decision == "approve":
            author = await self.session.scalar(
                select(User.id).where(
                    User.id == comment.author_id,
                    User.status == UserStatus.ACTIVE,
                    User.deleted_at.is_(None),
                    or_(
                        User.email_verified_at.is_not(None),
                        User.admin_approved_at.is_not(None),
                    ),
                )
            )
            if author is None:
                raise CommunityError()
            await live_revision(self.session, comment.publication_id, comment.language)
            if comment.parent_id is not None:
                parent = await self.session.get(Comment, comment.parent_id, populate_existing=True)
                if parent is None:
                    raise CommunityNotFound()
                await self._visible(parent)
        comment.status = {"approve": "approved", "reject": "rejected", "hide": "hidden"}[
            data.decision
        ]
        comment.moderated_by = principal.user_id
        comment.moderated_at = self.auth.clock()
        comment.moderation_reason = data.reason
        comment.version += 1
        return await self._record(
            principal, comment, "comment." + comment.status, reason=data.reason
        )

    async def moderate(
        self, principal: Principal, comment_id: uuid.UUID, data: CommentModeration
    ) -> CommentResponse:
        async with self._transaction(principal, P.COMMENTS_MODERATE):
            return await self._moderate(principal, await self._comment(comment_id), data)

    async def moderation_comments(
        self,
        principal: Principal,
        status: CommentStatus | None,
        publication_id: uuid.UUID | None,
        language: Language | None,
        limit: int,
        offset: int,
    ) -> list[CommentResponse]:
        async with self._transaction(principal, P.COMMENTS_READ_ALL):
            query = select(Comment)
            if status is not None:
                query = query.where(Comment.status == status)
            if publication_id is not None:
                query = query.where(Comment.publication_id == publication_id)
            if language is not None:
                query = query.where(Comment.language == language)
            rows = await self.session.scalars(
                query.order_by(Comment.created_at, Comment.id).limit(limit).offset(offset)
            )
            return [CommentResponse.model_validate(row) for row in rows]

    async def comment_events(
        self, principal: Principal, comment_id: uuid.UUID, limit: int, offset: int
    ) -> list[CommunityEventResponse]:
        async with self._transaction(principal, P.COMMENTS_READ_ALL):
            await self._comment(comment_id)
            rows = await self.session.scalars(
                select(CommentEvent)
                .where(CommentEvent.comment_id == comment_id)
                .order_by(CommentEvent.version)
                .limit(limit)
                .offset(offset)
            )
            return [CommunityEventResponse.model_validate(row) for row in rows]

    async def report(
        self, principal: Principal, comment_id: uuid.UUID, data: ReportCreate
    ) -> ReportResponse:
        async with self._transaction(principal, P.COMMENTS_REPORT, "report"):
            comment = await self._comment(comment_id)
            await self._visible(comment)
            self._version(comment, data.expected_version)
            if comment.author_id == principal.user_id:
                raise PermissionDenied()
            report = CommentReport(
                comment_id=comment_id,
                comment_version=comment.version,
                reported_by=principal.user_id,
                category=data.category,
                reason=data.reason,
            )
            self.session.add(report)
            return await self._record_report(
                principal,
                report,
                "report.created",
                reported_comment=CommentResponse.model_validate(comment).model_dump(mode="json"),
            )

    async def reports(
        self, principal: Principal, own: bool, status: ReportStatus | None, limit: int, offset: int
    ) -> list[ReportResponse]:
        async with self._transaction(principal, P.COMMENTS_REPORT if own else P.COMMENTS_READ_ALL):
            query = select(CommentReport)
            if own:
                query = query.where(CommentReport.reported_by == principal.user_id)
            if status is not None:
                query = query.where(CommentReport.status == status)
            rows = await self.session.scalars(
                query.order_by(CommentReport.created_at, CommentReport.id)
                .limit(limit)
                .offset(offset)
            )
            return [ReportResponse.model_validate(row) for row in rows]

    async def _report(self, report_id: uuid.UUID) -> tuple[Comment, CommentReport]:
        comment_id = await self.session.scalar(
            select(CommentReport.comment_id).where(CommentReport.id == report_id)
        )
        if comment_id is None:
            raise CommunityNotFound()
        comment = await self._comment(comment_id)
        report = await self.session.scalar(
            select(CommentReport).where(CommentReport.id == report_id).with_for_update()
        )
        if report is None:
            raise CommunityNotFound()
        return comment, report

    async def resolve(
        self, principal: Principal, report_id: uuid.UUID, data: ReportResolve
    ) -> ReportResponse:
        async with self._transaction(principal, P.COMMENTS_MODERATE):
            comment, report = await self._report(report_id)
            self._version(report, data.expected_version)
            if report.status != "open":
                raise CommunityError()
            if principal.user_id in (report.reported_by, comment.author_id):
                raise PermissionDenied()
            if data.hide_comment:
                if comment.version != report.comment_version:
                    raise CommunityVersionConflict()
                await self._moderate(
                    principal,
                    comment,
                    CommentModeration(
                        expected_version=data.comment_expected_version or 0,
                        decision="hide",
                        reason=data.reason,
                    ),
                )
            report.status = "resolved" if data.decision == "resolve" else "dismissed"
            report.resolved_by = principal.user_id
            report.resolved_at = self.auth.clock()
            report.resolution_reason = data.reason
            report.version += 1
            return await self._record_report(
                principal, report, "report." + report.status, hide_comment=data.hide_comment
            )

    async def report_events(
        self, principal: Principal, report_id: uuid.UUID, limit: int, offset: int
    ) -> list[CommunityEventResponse]:
        async with self._transaction(principal, P.COMMENTS_READ_ALL):
            await self._report(report_id)
            rows = await self.session.scalars(
                select(ReportEvent)
                .where(ReportEvent.report_id == report_id)
                .order_by(ReportEvent.version)
                .limit(limit)
                .offset(offset)
            )
            return [CommunityEventResponse.model_validate(row) for row in rows]
