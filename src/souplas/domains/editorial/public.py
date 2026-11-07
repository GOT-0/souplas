import uuid
from datetime import datetime

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from souplas.core.config import get_settings
from souplas.domains.editorial.errors import EditorialNotFound
from souplas.models.editorial import LiveTranslation, Publication
from souplas.models.media import LiveMedia, MediaAsset
from souplas.schemas.editorial import (
    Language,
    PublicPublicationResponse,
    PublicPublicationSummary,
)
from souplas.schemas.media import PublicMedia


class PublicPublicationService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def _query() -> Select[uuid.UUID, str, str, str, str, str, datetime | None]:
        return (
            select(
                Publication.id,
                LiveTranslation.language,
                LiveTranslation.slug,
                LiveTranslation.title,
                LiveTranslation.excerpt,
                LiveTranslation.body,
                Publication.published_at,
            )
            .join(
                LiveTranslation,
                (LiveTranslation.publication_id == Publication.id)
                & (LiveTranslation.version == Publication.published_version),
            )
            .where(Publication.published_at.is_not(None))
        )

    async def list_publications(
        self, language: Language, limit: int, offset: int
    ) -> list[PublicPublicationSummary]:
        async with self.session.begin():
            rows = await self.session.execute(
                self._query()
                .with_only_columns(
                    Publication.id,
                    LiveTranslation.language,
                    LiveTranslation.slug,
                    LiveTranslation.title,
                    LiveTranslation.excerpt,
                    Publication.published_at,
                )
                .where(LiveTranslation.language == language)
                .order_by(Publication.published_at.desc(), Publication.id)
                .limit(limit)
                .offset(offset)
            )
            return [PublicPublicationSummary.model_validate(dict(row)) for row in rows.mappings()]

    async def get(self, language: Language, slug: str) -> PublicPublicationResponse:
        async with self.session.begin():
            row = (
                (
                    await self.session.execute(
                        self._query().where(
                            LiveTranslation.language == language, LiveTranslation.slug == slug
                        )
                    )
                )
                .mappings()
                .one_or_none()
            )
            if row is None:
                raise EditorialNotFound()
            response = PublicPublicationResponse.model_validate(dict(row))
            media_rows = await self.session.execute(
                select(LiveMedia, MediaAsset)
                .join(MediaAsset, MediaAsset.id == LiveMedia.media_id)
                .join(Publication, Publication.id == LiveMedia.publication_id)
                .where(
                    LiveMedia.publication_id == response.id,
                    LiveMedia.language == language,
                    LiveMedia.version == Publication.published_version,
                    MediaAsset.status == "active",
                )
                .order_by(LiveMedia.position)
            )
            response.media = [
                PublicMedia(
                    media_id=asset.id,
                    language=placement.language,
                    position=placement.position,
                    is_cover=placement.is_cover,
                    alt_text=placement.alt_text,
                    caption=placement.caption,
                    credit=asset.credit,
                    license=asset.license,
                    content_type=asset.content_type,
                    width=asset.width,
                    height=asset.height,
                    url=f"{get_settings().api_v1_prefix}/media/{asset.id}/content",
                )
                for placement, asset in media_rows
            ]
            return response
