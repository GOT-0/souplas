"""Pseudonymous public interactions; raw visitor secrets never enter the database."""

import re
import uuid

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from souplas.domains.auth.security import token_hash, utcnow
from souplas.domains.auth.service import AuthService
from souplas.domains.community.errors import (
    CommunityError,
    CommunityNotFound,
    CommunityVersionConflict,
)
from souplas.domains.community.public import live_revision, visible_comments
from souplas.models.community import (
    Comment,
    CommentEvent,
    CommentReport,
    GuestPublicationLike,
    ReportEvent,
)
from souplas.schemas.community import (
    CommentResponse,
    GuestCommentCreate,
    Language,
    ReportCreate,
    ReportResponse,
)


class GuestCommunityService:
    def __init__(self, session: AsyncSession, auth: AuthService) -> None:
        self.session = session
        self.auth = auth

    @staticmethod
    def identity(secret: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_-]{40,80}", secret):
            raise CommunityError()
        return token_hash(secret)

    async def create(
        self, publication_id: uuid.UUID, data: GuestCommentCreate, secret: str, address: str
    ) -> CommentResponse:
        guest_hash = self.identity(secret)
        await self.auth.rate_limit(f"guest-comment:{guest_hash}", 4, 300)
        if address not in {"127.0.0.1", "::1"}:
            await self.auth.rate_limit(f"guest-comment-ip:{address}", 12, 300)
        async with self.session.begin():
            revision = await live_revision(self.session, publication_id, data.language)
            if data.parent_id is not None:
                await self.session.scalar(
                    select(Comment.id).where(Comment.id == data.parent_id).with_for_update()
                )
                parent = await self.session.scalar(
                    visible_comments().where(
                        Comment.id == data.parent_id,
                        Comment.publication_id == publication_id,
                        Comment.language == data.language,
                        Comment.parent_id.is_(None),
                    )
                )
                if parent is None:
                    raise CommunityNotFound()
                if parent.version != data.parent_version:
                    raise CommunityVersionConflict()
            comment = Comment(
                publication_id=publication_id,
                source_revision=revision,
                language=data.language,
                parent_id=data.parent_id,
                parent_version=data.parent_version,
                author_id=None,
                guest_hash=guest_hash,
                author_display_name=data.pseudonym,
                body=data.body,
                status="approved",
            )
            self.session.add(comment)
            await self.session.flush()
            response = CommentResponse.model_validate(comment)
            self.session.add(
                CommentEvent(
                    comment_id=comment.id,
                    version=1,
                    actor_id=None,
                    guest_hash=guest_hash,
                    action="comment.created",
                    occurred_at=utcnow(),
                    details={"snapshot": response.model_dump(mode="json")},
                )
            )
            return response

    async def report(
        self, comment_id: uuid.UUID, data: ReportCreate, secret: str, address: str
    ) -> ReportResponse:
        guest_hash = self.identity(secret)
        await self.auth.rate_limit(f"guest-report:{guest_hash}", 5, 3600)
        if address not in {"127.0.0.1", "::1"}:
            await self.auth.rate_limit(f"guest-report-ip:{address}", 20, 3600)
        async with self.session.begin():
            await self.session.scalar(
                select(Comment.id).where(Comment.id == comment_id).with_for_update()
            )
            comment = await self.session.scalar(visible_comments().where(Comment.id == comment_id))
            if comment is None:
                raise CommunityNotFound()
            if comment.version != data.expected_version:
                raise CommunityVersionConflict()
            if comment.guest_hash == guest_hash:
                raise CommunityError()
            existing = await self.session.scalar(
                select(CommentReport.id).where(
                    CommentReport.comment_id == comment_id,
                    CommentReport.comment_version == comment.version,
                    CommentReport.guest_hash == guest_hash,
                )
            )
            if existing is not None:
                raise CommunityError()
            report = CommentReport(
                comment_id=comment_id,
                comment_version=comment.version,
                reported_by=None,
                guest_hash=guest_hash,
                category=data.category,
                reason=data.reason,
            )
            self.session.add(report)
            await self.session.flush()
            response = ReportResponse.model_validate(report)
            self.session.add(
                ReportEvent(
                    report_id=report.id,
                    version=1,
                    actor_id=None,
                    guest_hash=guest_hash,
                    action="report.created",
                    occurred_at=utcnow(),
                    details={
                        "snapshot": response.model_dump(mode="json"),
                        "reported_comment": CommentResponse.model_validate(comment).model_dump(
                            mode="json"
                        ),
                    },
                )
            )
            return response

    async def liked(self, publication_id: uuid.UUID, language: Language, secret: str) -> bool:
        guest_hash = self.identity(secret)
        async with self.session.begin():
            await live_revision(self.session, publication_id, language)
            return bool(
                await self.session.scalar(
                    select(GuestPublicationLike.active).where(
                        GuestPublicationLike.publication_id == publication_id,
                        GuestPublicationLike.guest_hash == guest_hash,
                    )
                )
            )

    async def set_like(
        self,
        publication_id: uuid.UUID,
        language: Language,
        secret: str,
        address: str,
        active: bool,
    ) -> bool:
        guest_hash = self.identity(secret)
        await self.auth.rate_limit(f"guest-like:{guest_hash}", 12, 3600)
        if address not in {"127.0.0.1", "::1"}:
            await self.auth.rate_limit(f"guest-like-ip:{address}", 60, 3600)
        async with self.session.begin():
            await live_revision(self.session, publication_id, language)
            if active:
                await self.session.execute(
                    insert(GuestPublicationLike)
                    .values(publication_id=publication_id, guest_hash=guest_hash, active=True)
                    .on_conflict_do_update(
                        index_elements=[
                            GuestPublicationLike.publication_id,
                            GuestPublicationLike.guest_hash,
                        ],
                        set_={"active": True, "updated_at": func.now()},
                    )
                )
            else:
                await self.session.execute(
                    update(GuestPublicationLike)
                    .where(
                        GuestPublicationLike.publication_id == publication_id,
                        GuestPublicationLike.guest_hash == guest_hash,
                    )
                    .values(active=False, updated_at=func.now())
                )
            return active
