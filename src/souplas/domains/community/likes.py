import uuid

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.community.public import live_revision
from souplas.domains.identity.rbac import PermissionCode
from souplas.models.community import GuestPublicationLike, PublicationLike
from souplas.models.identity import User
from souplas.schemas.community import Language


class PublicationLikeService:
    def __init__(self, session: AsyncSession, auth: AuthService) -> None:
        self.session = session
        self.auth = auth

    async def count(self, publication_id: uuid.UUID, language: Language) -> int:
        async with self.session.begin():
            await live_revision(self.session, publication_id, language)
            result = await self.session.scalar(
                select(func.count())
                .select_from(PublicationLike)
                .where(
                    PublicationLike.publication_id == publication_id,
                    PublicationLike.active.is_(True),
                )
            )
            guests = await self.session.scalar(
                select(func.count())
                .select_from(GuestPublicationLike)
                .where(
                    GuestPublicationLike.publication_id == publication_id,
                    GuestPublicationLike.active.is_(True),
                )
            )
            return (result or 0) + (guests or 0)

    async def own(
        self, principal: Principal, publication_id: uuid.UUID, language: Language
    ) -> bool:
        async with self.session.begin():
            await self.auth.authorize(principal, PermissionCode.PUBLICATIONS_LIKE)
            await live_revision(self.session, publication_id, language)
            return bool(
                await self.session.scalar(
                    select(PublicationLike.active).where(
                        PublicationLike.publication_id == publication_id,
                        PublicationLike.user_id == principal.user_id,
                    )
                )
            )

    async def set_like(
        self, principal: Principal, publication_id: uuid.UUID, language: Language, active: bool
    ) -> bool:
        async with self.session.begin():
            await self.session.scalar(
                select(User.id).where(User.id == principal.user_id).with_for_update()
            )
            await self.auth.authorize(principal, PermissionCode.PUBLICATIONS_LIKE)
            await live_revision(self.session, publication_id, language)
            if active:
                await self.session.execute(
                    insert(PublicationLike)
                    .values(publication_id=publication_id, user_id=principal.user_id, active=True)
                    .on_conflict_do_update(
                        index_elements=[PublicationLike.publication_id, PublicationLike.user_id],
                        set_={"active": True, "updated_at": func.now()},
                    )
                )
            else:
                await self.session.execute(
                    update(PublicationLike)
                    .where(
                        PublicationLike.publication_id == publication_id,
                        PublicationLike.user_id == principal.user_id,
                    )
                    .values(active=False, updated_at=func.now())
                )
            return active
