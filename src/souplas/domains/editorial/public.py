import unicodedata
import uuid
from datetime import date, datetime

from sqlalchemy import Integer, Select, cast, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy.sql.elements import ColumnElement

from souplas.core.config import get_settings
from souplas.domains.editorial.errors import EditorialInvalidFilters, EditorialNotFound
from souplas.models.editorial import (
    Country,
    HaitiDepartment,
    HomepageSelection,
    LiveTranslation,
    Publication,
    PublicationEvent,
    PublicationRevision,
    TranslationWorkflow,
)
from souplas.models.identity import UserProfile
from souplas.models.media import LiveMedia, MediaAsset
from souplas.models.reporting import Report
from souplas.schemas.editorial import (
    EditorialCategory,
    EditorialRubric,
    EditorialTopic,
    GeographicScope,
    Language,
    PublicPublicationCard,
    PublicPublicationPage,
    PublicPublicationResponse,
    PublicPublicationSummary,
)
from souplas.schemas.media import PublicMedia

_ACCENT_SOURCE = "àáâãäåèéêëìíîïòóôõöùúûüýÿçñ"
_ACCENT_TARGET = "aaaaaaeeeeiiiiooooouuuuyycn"


class PublicPublicationService:
    async def _validate_filters(
        self,
        scope: GeographicScope | None,
        department: str | None,
        country: str | None,
        continent: str | None,
        start: date | None,
        end: date | None,
    ) -> None:
        if start is not None and end is not None and start > end:
            raise EditorialInvalidFilters()
        if department is not None:
            if (
                scope not in (None, "regional")
                or country not in (None, "HT")
                or continent is not None
            ):
                raise EditorialInvalidFilters()
            if not await self.session.scalar(
                select(HaitiDepartment.code).where(HaitiDepartment.code == department)
            ):
                raise EditorialInvalidFilters()
        if scope in ("regional", "national") and (
            country not in (None, "HT") or continent is not None
        ):
            raise EditorialInvalidFilters()
        if continent is not None and continent not in (
            "Africa",
            "America",
            "Antarctica",
            "Asia",
            "Europe",
            "Oceania",
        ):
            raise EditorialInvalidFilters()
        if country is not None:
            found = await self.session.get(Country, country)
            if (
                found is None
                or (scope == "international" and country == "HT")
                or (continent is not None and found.continent != continent)
            ):
                raise EditorialInvalidFilters()

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def homepage(self, language: Language) -> list[PublicPublicationCard]:
        async with self.session.begin():
            selection = await self.session.get(HomepageSelection, 1)
            ids = selection.publication_ids if selection else []
            first_release = (
                select(
                    PublicationEvent.publication_id.label("publication_id"),
                    func.min(PublicationEvent.occurred_at).label("first_at"),
                )
                .join(
                    PublicationRevision,
                    (PublicationRevision.publication_id == PublicationEvent.publication_id)
                    & (
                        PublicationRevision.version
                        == cast(PublicationEvent.details["approved_version"].astext, Integer)
                    ),
                )
                .where(
                    PublicationEvent.action == "publication.published",
                    PublicationRevision.snapshot["translations"].contains([{"language": language}]),
                )
                .group_by(PublicationEvent.publication_id)
                .subquery()
            )
            query = (
                self._query()
                .with_only_columns(
                    Publication.id,
                    LiveTranslation.language,
                    LiveTranslation.slug,
                    LiveTranslation.title,
                    LiveTranslation.excerpt,
                    func.coalesce(
                        first_release.c.first_at,
                        TranslationWorkflow.first_published_at,
                        Publication.published_at,
                    ).label("published_at"),
                    PublicationRevision.snapshot["geographic_scope"].astext.label(
                        "geographic_scope"
                    ),
                    PublicationRevision.snapshot["category"].astext.label("category"),
                    func.coalesce(
                        PublicationRevision.snapshot["topics"], text("'[]'::jsonb")
                    ).label("topics"),
                    func.coalesce(
                        PublicationRevision.snapshot["country_code"].astext,
                        Publication.country_code,
                    ).label("country_code"),
                    PublicationRevision.snapshot["department_code"].astext.label("department_code"),
                    PublicationRevision.snapshot["locality"].astext.label("locality"),
                    Country.continent.label("continent"),
                )
                .outerjoin(first_release, first_release.c.publication_id == Publication.id)
                .where(LiveTranslation.language == language)
            )
            selected = []
            if ids:
                rows = await self.session.execute(query.where(Publication.id.in_(ids)))
                by_id = {
                    row["id"]: PublicPublicationCard.model_validate(dict(row))
                    for row in rows.mappings()
                }
                selected = [by_id[identifier] for identifier in ids if identifier in by_id]
            if selected:
                cards = selected
            else:
                rows = await self.session.execute(
                    query.order_by(
                        func.coalesce(
                            first_release.c.first_at,
                            TranslationWorkflow.first_published_at,
                            Publication.published_at,
                        ).desc(),
                        Publication.id,
                    ).limit(3)
                )
                cards = [PublicPublicationCard.model_validate(dict(row)) for row in rows.mappings()]
            if cards:
                media_rows = await self.session.execute(
                    select(LiveMedia, MediaAsset)
                    .join(MediaAsset, MediaAsset.id == LiveMedia.media_id)
                    .join(Publication, Publication.id == LiveMedia.publication_id)
                    .join(
                        LiveTranslation,
                        (LiveTranslation.publication_id == LiveMedia.publication_id)
                        & (LiveTranslation.language == LiveMedia.language),
                    )
                    .where(
                        LiveMedia.publication_id.in_([card.id for card in cards]),
                        LiveMedia.language == language,
                        LiveMedia.version == LiveTranslation.version,
                        MediaAsset.status == "active",
                    )
                    .order_by(
                        LiveMedia.publication_id, LiveMedia.is_cover.desc(), LiveMedia.position
                    )
                )
                covers: dict[uuid.UUID, PublicMedia] = {}
                for placement, asset in media_rows:
                    if placement.publication_id not in covers:
                        covers[placement.publication_id] = PublicMedia(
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
                for card in cards:
                    card.cover_media = covers.get(card.id)
            return cards

    async def countries(self) -> list[dict[str, str]]:
        async with self.session.begin():
            rows = await self.session.execute(
                select(Country.code, Country.alpha3, Country.name, Country.continent).order_by(
                    Country.name
                )
            )
            return [dict(row) for row in rows.mappings()]

    async def departments(self) -> list[dict[str, str]]:
        async with self.session.begin():
            rows = await self.session.execute(
                select(HaitiDepartment.code, HaitiDepartment.name).order_by(HaitiDepartment.name)
            )
            return [dict(row) for row in rows.mappings()]

    @staticmethod
    def _query() -> Select[tuple[uuid.UUID, str, str, str, str, str, datetime | None]]:
        return (
            select(
                Publication.id,
                LiveTranslation.language,
                LiveTranslation.slug,
                LiveTranslation.title,
                LiveTranslation.excerpt,
                LiveTranslation.body,
                func.coalesce(
                    TranslationWorkflow.first_published_at, Publication.published_at
                ).label("published_at"),
                PublicationRevision.snapshot["geographic_scope"].astext.label("geographic_scope"),
                PublicationRevision.snapshot["category"].astext.label("category"),
                func.coalesce(PublicationRevision.snapshot["topics"], text("'[]'::jsonb")).label(
                    "topics"
                ),
                func.coalesce(
                    PublicationRevision.snapshot["country_code"].astext, Publication.country_code
                ).label("country_code"),
                PublicationRevision.snapshot["department_code"].astext.label("department_code"),
                PublicationRevision.snapshot["locality"].astext.label("locality"),
                Country.continent.label("continent"),
            )
            .join(
                LiveTranslation,
                LiveTranslation.publication_id == Publication.id,
            )
            .join(
                TranslationWorkflow,
                (TranslationWorkflow.publication_id == LiveTranslation.publication_id)
                & (TranslationWorkflow.language == LiveTranslation.language)
                & (TranslationWorkflow.published_version == LiveTranslation.version),
            )
            .join(
                PublicationRevision,
                (PublicationRevision.publication_id == Publication.id)
                & (PublicationRevision.version == Publication.published_version),
            )
            .outerjoin(
                Country,
                Country.code
                == func.coalesce(
                    PublicationRevision.snapshot["country_code"].astext, Publication.country_code
                ),
            )
            .where(Publication.published_at.is_not(None))
        )

    async def list_publications(
        self,
        language: Language,
        limit: int,
        offset: int,
        geographic_scope: GeographicScope | None = None,
        category: EditorialCategory | None = None,
        topic: EditorialTopic | None = None,
        major_issues: bool = False,
        department_code: str | None = None,
        country_code: str | None = None,
        continent: str | None = None,
        published_from: date | None = None,
        published_to: date | None = None,
    ) -> list[PublicPublicationSummary]:
        async with self.session.begin():
            await self._validate_filters(
                geographic_scope,
                department_code,
                country_code,
                continent,
                published_from,
                published_to,
            )
            query = (
                self._query()
                .with_only_columns(
                    Publication.id,
                    LiveTranslation.language,
                    LiveTranslation.slug,
                    LiveTranslation.title,
                    LiveTranslation.excerpt,
                    func.coalesce(
                        TranslationWorkflow.first_published_at, Publication.published_at
                    ).label("published_at"),
                    PublicationRevision.snapshot["geographic_scope"].astext.label(
                        "geographic_scope"
                    ),
                    PublicationRevision.snapshot["category"].astext.label("category"),
                    func.coalesce(
                        PublicationRevision.snapshot["topics"], text("'[]'::jsonb")
                    ).label("topics"),
                    func.coalesce(
                        PublicationRevision.snapshot["country_code"].astext,
                        Publication.country_code,
                    ).label("country_code"),
                    PublicationRevision.snapshot["department_code"].astext.label("department_code"),
                    PublicationRevision.snapshot["locality"].astext.label("locality"),
                    Country.continent.label("continent"),
                )
                .where(LiveTranslation.language == language)
            )
            if geographic_scope is not None:
                query = query.where(
                    PublicationRevision.snapshot["geographic_scope"].astext == geographic_scope
                )
            if category is not None:
                query = query.where(PublicationRevision.snapshot["category"].astext == category)
            if department_code is not None:
                query = query.where(
                    PublicationRevision.snapshot["department_code"].astext == department_code
                )
            if country_code is not None:
                query = query.where(
                    func.coalesce(
                        PublicationRevision.snapshot["country_code"].astext,
                        Publication.country_code,
                    )
                    == country_code
                )
            if continent is not None:
                query = query.where(Country.continent == continent)
            if published_from is not None:
                query = query.where(
                    func.date(TranslationWorkflow.first_published_at) >= published_from
                )
            if published_to is not None:
                query = query.where(
                    func.date(TranslationWorkflow.first_published_at) <= published_to
                )
            if topic is not None:
                query = query.where(PublicationRevision.snapshot["topics"].contains([topic]))
            if major_issues:
                query = query.where(
                    or_(
                        *(
                            PublicationRevision.snapshot["topics"].contains([issue])
                            for issue in (
                                "environnement",
                                "sante",
                                "education",
                                "initiatives-citoyennes",
                            )
                        )
                    )
                )
            rows = await self.session.execute(
                query.order_by(TranslationWorkflow.first_published_at.desc(), Publication.id)
                .limit(limit)
                .offset(offset)
            )
            return [PublicPublicationSummary.model_validate(dict(row)) for row in rows.mappings()]

    async def search_publications(
        self,
        language: Language,
        limit: int,
        offset: int,
        query: str | None = None,
        rubric: EditorialRubric | None = None,
        geographic_scope: GeographicScope | None = None,
        department_code: str | None = None,
        country_code: str | None = None,
        continent: str | None = None,
        published_from: date | None = None,
        published_to: date | None = None,
    ) -> PublicPublicationPage:
        normalized_query = self._normalize_query(query) if query else ""
        async with self.session.begin():
            await self._validate_filters(
                geographic_scope,
                department_code,
                country_code,
                continent,
                published_from,
                published_to,
            )
            statement = (
                self._query()
                .outerjoin(Report, Report.id == Publication.source_report_id)
                .outerjoin(
                    UserProfile,
                    UserProfile.user_id == func.coalesce(Report.created_by, Publication.created_by),
                )
                .where(LiveTranslation.language == language)
            )
            filters = []
            if rubric is not None:
                filters.append(PublicationRevision.snapshot["category"].astext == rubric)
            if geographic_scope is not None:
                filters.append(
                    PublicationRevision.snapshot["geographic_scope"].astext == geographic_scope
                )
            if department_code is not None:
                filters.append(
                    PublicationRevision.snapshot["department_code"].astext == department_code
                )
            if country_code is not None:
                filters.append(
                    func.coalesce(
                        PublicationRevision.snapshot["country_code"].astext,
                        Publication.country_code,
                    )
                    == country_code
                )
            if continent is not None:
                filters.append(Country.continent == continent)
            if published_from is not None:
                filters.append(func.date(TranslationWorkflow.first_published_at) >= published_from)
            if published_to is not None:
                filters.append(func.date(TranslationWorkflow.first_published_at) <= published_to)
            if normalized_query:
                pattern = (
                    "%"
                    + (
                        normalized_query.replace("\\", "\\\\")
                        .replace("%", "\\%")
                        .replace("_", "\\_")
                    )
                    + "%"
                )
                searchable_fields = (
                    LiveTranslation.title,
                    LiveTranslation.body,
                    LiveTranslation.excerpt,
                    UserProfile.display_name,
                    PublicationRevision.snapshot["category"].astext,
                    PublicationRevision.snapshot["topics"].astext,
                )
                filters.append(
                    or_(
                        *(
                            self._normalized_field(field).like(pattern, escape="\\")
                            for field in searchable_fields
                        )
                    )
                )

            filtered_statement = statement.where(*filters)
            total = await self.session.scalar(
                select(func.count()).select_from(filtered_statement.order_by(None).subquery())
            )
            rows = await self.session.execute(
                filtered_statement.with_only_columns(
                    Publication.id,
                    LiveTranslation.language,
                    LiveTranslation.slug,
                    LiveTranslation.title,
                    LiveTranslation.excerpt,
                    func.coalesce(
                        TranslationWorkflow.first_published_at, Publication.published_at
                    ).label("published_at"),
                    PublicationRevision.snapshot["geographic_scope"].astext.label(
                        "geographic_scope"
                    ),
                    PublicationRevision.snapshot["category"].astext.label("category"),
                    func.coalesce(
                        PublicationRevision.snapshot["topics"], text("'[]'::jsonb")
                    ).label("topics"),
                    func.coalesce(
                        PublicationRevision.snapshot["country_code"].astext,
                        Publication.country_code,
                    ).label("country_code"),
                    PublicationRevision.snapshot["department_code"].astext.label("department_code"),
                    PublicationRevision.snapshot["locality"].astext.label("locality"),
                    Country.continent.label("continent"),
                    UserProfile.display_name.label("author_display_name"),
                )
                .order_by(TranslationWorkflow.first_published_at.desc(), Publication.id)
                .limit(limit)
                .offset(offset)
            )
            items = [PublicPublicationCard.model_validate(dict(row)) for row in rows.mappings()]
            if items:
                media_rows = await self.session.execute(
                    select(LiveMedia, MediaAsset)
                    .join(MediaAsset, MediaAsset.id == LiveMedia.media_id)
                    .join(Publication, Publication.id == LiveMedia.publication_id)
                    .join(
                        LiveTranslation,
                        (LiveTranslation.publication_id == LiveMedia.publication_id)
                        & (LiveTranslation.language == LiveMedia.language),
                    )
                    .where(
                        LiveMedia.publication_id.in_([item.id for item in items]),
                        LiveMedia.language == language,
                        LiveMedia.version == LiveTranslation.version,
                        MediaAsset.status == "active",
                    )
                    .order_by(
                        LiveMedia.publication_id,
                        LiveMedia.is_cover.desc(),
                        LiveMedia.position,
                    )
                )
                covers: dict[uuid.UUID, PublicMedia] = {}
                for placement, asset in media_rows:
                    if placement.publication_id in covers:
                        continue
                    covers[placement.publication_id] = PublicMedia(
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
                for item in items:
                    item.cover_media = covers.get(item.id)

            return PublicPublicationPage(
                items=items,
                total=total or 0,
                limit=limit,
                offset=offset,
            )

    @staticmethod
    def _normalize_query(value: str) -> str:
        decomposed = unicodedata.normalize("NFD", value.casefold())
        return "".join(
            character for character in decomposed if not unicodedata.combining(character)
        )

    @staticmethod
    def _normalized_field(
        field: ColumnElement[str | None] | InstrumentedAttribute[str],
    ) -> ColumnElement[str]:
        return func.lower(
            func.translate(
                func.coalesce(field, ""),
                _ACCENT_SOURCE + _ACCENT_SOURCE.upper(),
                _ACCENT_TARGET * 2,
            )
        )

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
            localized = await self.session.execute(
                select(LiveTranslation.language, LiveTranslation.slug)
                .join(Publication, Publication.id == LiveTranslation.publication_id)
                .where(
                    LiveTranslation.publication_id == response.id,
                    Publication.published_at.is_not(None),
                )
            )
            response.available_languages = dict(localized.all())
            media_rows = await self.session.execute(
                select(LiveMedia, MediaAsset)
                .join(MediaAsset, MediaAsset.id == LiveMedia.media_id)
                .join(Publication, Publication.id == LiveMedia.publication_id)
                .join(
                    LiveTranslation,
                    (LiveTranslation.publication_id == LiveMedia.publication_id)
                    & (LiveTranslation.language == LiveMedia.language),
                )
                .where(
                    LiveMedia.publication_id == response.id,
                    LiveMedia.language == language,
                    LiveMedia.version == LiveTranslation.version,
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
