import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from souplas.core.config import Settings
from souplas.domains.auth.security import utcnow
from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.identity.rbac import PermissionCode as P
from souplas.domains.identity.rbac import get_permissions
from souplas.domains.media.errors import MediaError, MediaNotFound, MediaTooLarge
from souplas.domains.media.storage import LocalMediaStorage, prepare_image
from souplas.models.advertising import Advertisement
from souplas.models.editorial import LiveTranslation, Publication
from souplas.models.identity import User
from souplas.models.media import LiveMedia, MediaAsset, MediaEvent, PublicationMedia
from souplas.schemas.editorial import PublicationAction
from souplas.schemas.media import MediaMetadata, MediaResponse


class MediaService:
    def __init__(self, auth: AuthService) -> None:
        self.auth = auth
        self.session = auth.session
        self.storage = LocalMediaStorage(auth.settings.media_storage_path)

    @asynccontextmanager
    async def _transaction(
        self, principal: Principal, permission: str | None
    ) -> AsyncIterator[None]:
        async with self.session.begin():
            await self.session.scalar(
                select(User.id).where(User.id == principal.user_id).with_for_update()
            )
            if permission is None:
                permissions = await get_permissions(self.session, principal.user_id)
                permission = (
                    P.MEDIA_READ_ALL if P.MEDIA_READ_ALL in permissions else P.MEDIA_READ_OWN
                )
            await self.auth.authorize(principal, permission)
            yield

    async def readable_asset(
        self, principal: Principal, media_id: uuid.UUID, *, lock: bool = False
    ) -> MediaAsset:
        permissions = await get_permissions(self.session, principal.user_id)
        await self.auth.authorize(
            principal, P.MEDIA_READ_ALL if P.MEDIA_READ_ALL in permissions else P.MEDIA_READ_OWN
        )
        query = select(MediaAsset).where(MediaAsset.id == media_id)
        if P.MEDIA_READ_ALL not in permissions:
            query = query.where(MediaAsset.uploaded_by == principal.user_id)
        if lock:
            query = query.with_for_update()
        asset = await self.session.scalar(query)
        if asset is None:
            raise MediaNotFound()
        return asset

    async def upload(
        self, principal: Principal, file: UploadFile, metadata: MediaMetadata
    ) -> MediaResponse:
        # Authenticate before reading or decoding; do not hold SQL locks while decoding.
        async with self._transaction(principal, P.MEDIA_UPLOAD):
            pass
        data = bytearray()
        while chunk := await file.read(65536):
            data.extend(chunk)
            if len(data) > self.auth.settings.media_max_bytes:
                raise MediaTooLarge()
        image = await asyncio.to_thread(prepare_image, bytes(data), self.auth.settings)
        media_id = uuid.uuid4()
        key = f"{media_id.hex}.{image.extension}"
        await asyncio.to_thread(self.storage.write, key, image.data)
        try:
            async with self._transaction(principal, P.MEDIA_UPLOAD):
                asset = MediaAsset(
                    id=media_id,
                    uploaded_by=principal.user_id,
                    storage_key=key,
                    content_type=image.content_type,
                    sha256=image.sha256,
                    size_bytes=len(image.data),
                    width=image.width,
                    height=image.height,
                    **metadata.model_dump(),
                )
                self.session.add(asset)
                await self.session.flush()
                result = MediaResponse.model_validate(asset)
                self.session.add(
                    MediaEvent(
                        media_id=asset.id,
                        version=1,
                        actor_id=principal.user_id,
                        action="media.uploaded",
                        details={"snapshot": result.model_dump(mode="json")},
                        occurred_at=self.auth.clock(),
                    )
                )
                return result
        except BaseException:
            await asyncio.to_thread(self.storage.remove_failed_upload, key)
            raise

    async def get(self, principal: Principal, media_id: uuid.UUID) -> MediaResponse:
        async with self._transaction(principal, None):
            return MediaResponse.model_validate(await self.readable_asset(principal, media_id))

    async def list_assets(
        self, principal: Principal, include_archived: bool, limit: int, offset: int
    ) -> list[MediaResponse]:
        async with self._transaction(principal, None):
            permissions = await get_permissions(self.session, principal.user_id)
            query = select(MediaAsset)
            if P.MEDIA_READ_ALL not in permissions:
                query = query.where(MediaAsset.uploaded_by == principal.user_id)
            if not include_archived:
                query = query.where(MediaAsset.status == "active")
            rows = await self.session.scalars(
                query.order_by(MediaAsset.created_at.desc(), MediaAsset.id)
                .limit(limit)
                .offset(offset)
            )
            return [MediaResponse.model_validate(row) for row in rows]

    async def preview(self, principal: Principal, media_id: uuid.UUID) -> tuple[bytes, str]:
        async with self._transaction(principal, None):
            asset = await self.readable_asset(principal, media_id)
            data = await asyncio.to_thread(
                self.storage.read, asset.storage_key, asset.sha256, asset.size_bytes
            )
            return data, asset.content_type

    async def archive(
        self, principal: Principal, media_id: uuid.UUID, data: PublicationAction
    ) -> MediaResponse:
        async with self._transaction(principal, P.MEDIA_ARCHIVE):
            asset = await self.readable_asset(principal, media_id, lock=True)
            if asset.version != data.expected_version or asset.status != "active":
                raise MediaError()
            for table in (PublicationMedia, LiveMedia):
                if await self.session.scalar(select(exists().where(table.media_id == media_id))):
                    raise MediaError()
            if await self.session.scalar(
                select(
                    exists().where(
                        Advertisement.media_id == media_id, Advertisement.status != "archived"
                    )
                )
            ):
                raise MediaError()
            asset.status = "archived"
            asset.archived_by = principal.user_id
            asset.archived_at = self.auth.clock()
            asset.version += 1
            await self.session.flush()
            result = MediaResponse.model_validate(asset)
            self.session.add(
                MediaEvent(
                    media_id=asset.id,
                    version=asset.version,
                    actor_id=principal.user_id,
                    action="media.archived",
                    details={"reason": data.reason, "snapshot": result.model_dump(mode="json")},
                    occurred_at=self.auth.clock(),
                )
            )
            return result


class PublicMediaService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.storage = LocalMediaStorage(settings.media_storage_path)

    async def content(self, media_id: uuid.UUID) -> tuple[bytes, str]:
        async with self.session.begin():
            asset = await self.session.scalar(
                select(MediaAsset).where(
                    MediaAsset.id == media_id,
                    MediaAsset.status == "active",
                    or_(
                        exists().where(
                            LiveMedia.media_id == MediaAsset.id,
                            LiveMedia.publication_id == Publication.id,
                            LiveTranslation.publication_id == Publication.id,
                            LiveTranslation.language == LiveMedia.language,
                            LiveMedia.version == LiveTranslation.version,
                            Publication.published_at.is_not(None),
                        ),
                        exists().where(
                            Advertisement.media_id == MediaAsset.id,
                            Advertisement.status == "active",
                            Advertisement.starts_at <= utcnow(),
                            Advertisement.ends_at > utcnow(),
                        ),
                    ),
                )
            )
            if asset is None:
                raise MediaNotFound()
            data = await asyncio.to_thread(
                self.storage.read, asset.storage_key, asset.sha256, asset.size_bytes
            )
            return data, asset.content_type
