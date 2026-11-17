import uuid

from sqlalchemy import Select, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from souplas.domains.community.errors import CommunityNotFound
from souplas.models.community import Comment
from souplas.models.editorial import LiveTranslation, Publication
from souplas.models.identity import User, UserStatus
from souplas.schemas.community import Language, PublicComment


async def live_revision(session: AsyncSession, publication_id: uuid.UUID, language: str) -> int:
    version = await session.scalar(
        select(LiveTranslation.version)
        .join(Publication, Publication.id == LiveTranslation.publication_id)
        .where(
            Publication.id == publication_id,
            Publication.published_at.is_not(None),
            LiveTranslation.language == language,
            LiveTranslation.version == Publication.published_version,
        )
    )
    if version is None:
        raise CommunityNotFound()
    return version


def visible_comments() -> Select[Comment]:
    parent = aliased(Comment)
    parent_author = aliased(User)
    return (
        select(Comment)
        .join(User, User.id == Comment.author_id)
        .join(Publication, Publication.id == Comment.publication_id)
        .join(
            LiveTranslation,
            and_(
                LiveTranslation.publication_id == Publication.id,
                LiveTranslation.language == Comment.language,
                LiveTranslation.version == Publication.published_version,
            ),
        )
        .outerjoin(parent, parent.id == Comment.parent_id)
        .outerjoin(parent_author, parent_author.id == parent.author_id)
        .where(
            Comment.status == "approved",
            Publication.published_at.is_not(None),
            User.status == UserStatus.ACTIVE,
            User.deleted_at.is_(None),
            or_(
                User.email_verified_at.is_not(None),
                User.admin_approved_at.is_not(None),
            ),
            or_(
                Comment.parent_id.is_(None),
                and_(
                    parent.status == "approved",
                    parent_author.status == UserStatus.ACTIVE,
                    parent_author.deleted_at.is_(None),
                    or_(
                        parent_author.email_verified_at.is_not(None),
                        parent_author.admin_approved_at.is_not(None),
                    ),
                ),
            ),
        )
    )


class PublicCommunityService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, comment_id: uuid.UUID) -> PublicComment:
        async with self.session.begin():
            row = await self.session.scalar(visible_comments().where(Comment.id == comment_id))
            if row is None:
                raise CommunityNotFound()
            return PublicComment.model_validate(row)

    async def list_comments(
        self,
        publication_id: uuid.UUID,
        language: Language,
        parent_id: uuid.UUID | None,
        limit: int,
        offset: int,
    ) -> list[PublicComment]:
        async with self.session.begin():
            await live_revision(self.session, publication_id, language)
            if parent_id is not None:
                parent = await self.session.scalar(
                    visible_comments().where(
                        Comment.id == parent_id,
                        Comment.publication_id == publication_id,
                        Comment.language == language,
                        Comment.parent_id.is_(None),
                    )
                )
                if parent is None:
                    raise CommunityNotFound()
            rows = await self.session.scalars(
                visible_comments()
                .where(
                    Comment.publication_id == publication_id,
                    Comment.language == language,
                    Comment.parent_id == parent_id,
                )
                .order_by(Comment.created_at, Comment.id)
                .limit(limit)
                .offset(offset)
            )
            return [PublicComment.model_validate(row) for row in rows]
