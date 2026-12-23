from sqlalchemy import select

from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.editorial.errors import EditorialError, EditorialVersionConflict
from souplas.domains.identity.rbac import PermissionCode
from souplas.models.editorial import (
    HomepageSelection,
    HomepageSelectionEvent,
    LiveTranslation,
    Publication,
)
from souplas.models.identity import User
from souplas.schemas.editorial import HomepageSelectionResponse, HomepageSelectionUpdate


class HomepageSelectionService:
    def __init__(self, auth: AuthService) -> None:
        self.auth = auth
        self.session = auth.session

    async def read(self, principal: Principal) -> HomepageSelectionResponse:
        async with self.session.begin():
            await self.auth.authorize(principal, PermissionCode.HOMEPAGE_MANAGE)
            selection = await self.session.get(HomepageSelection, 1)
            assert selection is not None
            return HomepageSelectionResponse.model_validate(selection)

    async def update(
        self, principal: Principal, data: HomepageSelectionUpdate
    ) -> HomepageSelectionResponse:
        async with self.session.begin():
            await self.session.scalar(
                select(User.id).where(User.id == principal.user_id).with_for_update()
            )
            await self.auth.authorize(principal, PermissionCode.HOMEPAGE_MANAGE)
            ids = data.publication_ids
            if len(ids) != len(set(ids)):
                raise EditorialError()
            if ids:
                await self.session.scalars(
                    select(Publication.id)
                    .where(Publication.id.in_(ids))
                    .order_by(Publication.id)
                    .with_for_update()
                )
            selection = await self.session.scalar(
                select(HomepageSelection).where(HomepageSelection.id == 1).with_for_update()
            )
            assert selection is not None
            if selection.version != data.expected_version:
                raise EditorialVersionConflict()
            if ids:
                eligible = set(
                    await self.session.scalars(
                        select(Publication.id)
                        .join(LiveTranslation, LiveTranslation.publication_id == Publication.id)
                        .where(Publication.id.in_(ids), Publication.published_version.is_not(None))
                        .distinct()
                    )
                )
                if eligible != set(ids):
                    raise EditorialError()
            if selection.publication_ids != ids:
                selection.publication_ids = ids
                selection.version += 1
                self.session.add(
                    HomepageSelectionEvent(
                        version=selection.version,
                        actor_id=principal.user_id,
                        publication_ids=ids,
                    )
                )
            return HomepageSelectionResponse.model_validate(selection)
