import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from souplas.domains.advertising.errors import (
    AdvertisingError,
    AdvertisingNotFound,
    AdvertisingVersionConflict,
)
from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.identity.rbac import PermissionCode as P
from souplas.domains.identity.rbac import PermissionDenied, get_permissions, has_permission
from souplas.models.advertising import Advertisement, AdvertisementEvent
from souplas.models.identity import User
from souplas.models.media import MediaAsset
from souplas.schemas.advertising import (
    AdvertisementAction,
    AdvertisementContent,
    AdvertisementEventResponse,
    AdvertisementImage,
    AdvertisementResponse,
    AdvertisementUpdate,
    PublicAdvertisement,
)


class AdvertisingService:
    def __init__(self, auth: AuthService) -> None:
        self.auth, self.session = auth, auth.session

    @asynccontextmanager
    async def _transaction(self, principal: Principal, permission: str) -> AsyncIterator[None]:
        async with self.session.begin():
            await self.session.scalar(
                select(User.id).where(User.id == principal.user_id).with_for_update()
            )
            await self.auth.authorize(principal, permission)
            yield

    async def _media(self, identifiers: list[uuid.UUID]) -> None:
        rows = list(
            await self.session.scalars(
                select(MediaAsset)
                .where(MediaAsset.id.in_(identifiers))
                .order_by(MediaAsset.id)
                .with_for_update()
            )
        )
        if len(rows) != len(set(identifiers)) or any(row.status != "active" for row in rows):
            raise AdvertisingError()

    async def _campaign(
        self, identifier: uuid.UUID, expected: int | None = None, new_media: uuid.UUID | None = None
    ) -> Advertisement:
        previous = await self.session.scalar(
            select(Advertisement.media_id).where(Advertisement.id == identifier)
        )
        await self._media([i for i in {previous, new_media} if i is not None])
        row = await self.session.scalar(
            select(Advertisement)
            .where(Advertisement.id == identifier)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if row is None:
            raise AdvertisingNotFound()
        if row.media_id != previous or (expected is not None and row.version != expected):
            raise AdvertisingVersionConflict()
        return row

    async def _record(
        self,
        principal: Principal,
        row: Advertisement,
        action: str,
        reason: str | None = None,
        super_admin_override: bool = False,
    ) -> AdvertisementResponse:
        await self.session.flush()
        response = AdvertisementResponse.model_validate(row)
        details: dict[str, object] = {
            "snapshot": response.model_dump(mode="json"),
            "reason": reason,
        }
        if super_admin_override:
            details["super_admin_override"] = True
        self.session.add(
            AdvertisementEvent(
                advertisement_id=row.id,
                actor_id=principal.user_id,
                version=row.version,
                action=f"advertisement.{action}",
                occurred_at=self.auth.clock(),
                details=details,
            )
        )
        await self.session.flush()
        return response

    async def _readable_image(self, principal: Principal, media_id: uuid.UUID | None) -> None:
        if media_id is None:
            return
        permissions = await get_permissions(self.session, principal.user_id)
        permission = P.MEDIA_READ_ALL if P.MEDIA_READ_ALL in permissions else P.MEDIA_READ_OWN
        await self.auth.authorize(principal, permission)
        if permission == P.MEDIA_READ_OWN:
            owner = await self.session.scalar(
                select(MediaAsset.uploaded_by).where(MediaAsset.id == media_id)
            )
            if owner != principal.user_id:
                raise PermissionDenied()

    async def create(
        self, principal: Principal, data: AdvertisementContent
    ) -> AdvertisementResponse:
        async with self._transaction(principal, P.ADVERTISING_WRITE):
            await self._readable_image(principal, data.media_id)
            await self._media([data.media_id] if data.media_id else [])
            content = data.model_dump()
            content["destination_url"] = str(data.destination_url)
            row = Advertisement(created_by=principal.user_id, **content)
            self.session.add(row)
            return await self._record(principal, row, "created")

    async def update(
        self, principal: Principal, identifier: uuid.UUID, data: AdvertisementUpdate
    ) -> AdvertisementResponse:
        async with self._transaction(principal, P.ADVERTISING_WRITE):
            await self._readable_image(principal, data.media_id)
            row = await self._campaign(identifier, data.expected_version, data.media_id)
            if row.status not in ("draft", "paused"):
                raise AdvertisingError()
            for key, value in data.model_dump(exclude={"expected_version"}).items():
                setattr(row, key, str(value) if key == "destination_url" else value)
            row.status, row.activated_by, row.activated_at = "draft", None, None
            row.version += 1
            return await self._record(principal, row, "updated")

    async def transition(
        self, principal: Principal, identifier: uuid.UUID, action: str, data: AdvertisementAction
    ) -> AdvertisementResponse:
        async with self._transaction(principal, P.ADVERTISING_MANAGE):
            row = await self._campaign(identifier, data.expected_version)
            super_admin_override = False
            if action == "activate":
                if row.status not in ("draft", "paused") or row.ends_at <= self.auth.clock():
                    raise AdvertisingError()
                contributor = await self.session.scalar(
                    select(
                        exists().where(
                            AdvertisementEvent.advertisement_id == identifier,
                            AdvertisementEvent.actor_id == principal.user_id,
                            AdvertisementEvent.action.in_(
                                ("advertisement.created", "advertisement.updated")
                            ),
                        )
                    )
                )
                super_admin_override = row.created_by == principal.user_id or bool(contributor)
                if super_admin_override and not await has_permission(
                    self.session, principal.user_id, P.SUPER_ADMIN_MANAGE
                ):
                    raise PermissionDenied()
                row.status, row.activated_by, row.activated_at = (
                    "active",
                    principal.user_id,
                    self.auth.clock(),
                )
                event = "activated"
            elif action == "pause" and row.status == "active":
                row.status, event = "paused", "paused"
            elif action == "archive" and row.status != "archived":
                row.status, event = "archived", "archived"
            else:
                raise AdvertisingError()
            row.version += 1
            return await self._record(
                principal, row, event, data.reason, super_admin_override=super_admin_override
            )

    async def get(self, principal: Principal, identifier: uuid.UUID) -> AdvertisementResponse:
        async with self._transaction(principal, P.ADVERTISING_READ):
            row = await self.session.get(Advertisement, identifier)
            if row is None:
                raise AdvertisingNotFound()
            return AdvertisementResponse.model_validate(row)

    async def events(
        self, principal: Principal, identifier: uuid.UUID, limit: int, offset: int
    ) -> list[AdvertisementEventResponse]:
        async with self._transaction(principal, P.ADVERTISING_READ):
            if await self.session.get(Advertisement, identifier) is None:
                raise AdvertisingNotFound()
            rows = await self.session.scalars(
                select(AdvertisementEvent)
                .where(AdvertisementEvent.advertisement_id == identifier)
                .order_by(AdvertisementEvent.version.desc())
                .limit(limit)
                .offset(offset)
            )
            return [AdvertisementEventResponse.model_validate(row) for row in rows]

    async def list_campaigns(
        self, principal: Principal, limit: int, offset: int
    ) -> list[AdvertisementResponse]:
        async with self._transaction(principal, P.ADVERTISING_READ):
            rows = await self.session.scalars(
                select(Advertisement)
                .order_by(Advertisement.created_at.desc(), Advertisement.id)
                .limit(limit)
                .offset(offset)
            )
            return [AdvertisementResponse.model_validate(row) for row in rows]


def visible(now: datetime) -> list[ColumnElement[bool]]:
    # SQL expressions shared by delivery and measurement; callers pass an aware datetime.
    return [
        Advertisement.status == "active",
        Advertisement.starts_at <= now,
        Advertisement.ends_at > now,
        or_(
            Advertisement.media_id.is_(None),
            exists().where(MediaAsset.id == Advertisement.media_id, MediaAsset.status == "active"),
        ),
    ]


class PublicAdvertisingService:
    def __init__(self, session: AsyncSession, auth: AuthService) -> None:
        self.session, self.auth = session, auth

    async def placements(
        self, placement: str, language: str, limit: int
    ) -> list[PublicAdvertisement]:
        async with self.session.begin():
            rows = await self.session.scalars(
                select(Advertisement)
                .where(
                    *visible(self.auth.clock()),
                    Advertisement.placement == placement,
                    Advertisement.language == language,
                )
                .order_by(Advertisement.priority.desc(), Advertisement.starts_at, Advertisement.id)
                .limit(limit)
            )
            result = []
            for row in rows:
                asset = await self.session.get(MediaAsset, row.media_id) if row.media_id else None
                image = (
                    None
                    if asset is None
                    else AdvertisementImage(
                        media_id=asset.id,
                        url=f"{self.auth.settings.api_v1_prefix}/media/{asset.id}/content",
                        alt_text=row.alt_text or "",
                        credit=asset.credit,
                        license=asset.license,
                        width=asset.width,
                        height=asset.height,
                        content_type=asset.content_type,
                    )
                )
                result.append(
                    PublicAdvertisement(
                        id=row.id,
                        version=row.version,
                        advertiser_name=row.advertiser_name,
                        label={"fr": "Publicite", "ht": "Piblisite", "en": "Advertisement"}[
                            language
                        ],
                        headline=row.headline,
                        description=row.description,
                        destination_url=row.destination_url,
                        language=row.language,
                        placement=row.placement,
                        image=image,
                    )
                )
            return result
