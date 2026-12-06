import re
import unicodedata
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from itertools import count
from typing import Any

from sqlalchemy import delete, exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.editorial.errors import (
    EditorialError,
    EditorialIncompleteDraft,
    EditorialInvalidReport,
    EditorialNotFound,
    EditorialSlugConflict,
    EditorialVersionConflict,
)
from souplas.domains.identity.rbac import PermissionCode as P
from souplas.domains.identity.rbac import PermissionDenied, has_permission
from souplas.domains.media.errors import MediaError
from souplas.domains.media.service import MediaService
from souplas.models.editorial import (
    Country,
    HomepageSelection,
    HomepageSelectionEvent,
    LiveTranslation,
    Publication,
    PublicationEvent,
    PublicationRevision,
    PublicationTranslation,
    WithdrawalRequest,
)
from souplas.models.identity import User
from souplas.models.media import LiveMedia, MediaAsset, PublicationMedia
from souplas.models.reporting import Proposal, Report, ReportRevision, ReportStatus
from souplas.schemas.editorial import (
    EventResponse,
    Language,
    PublicationAction,
    PublicationCreate,
    PublicationResponse,
    PublicationRestore,
    PublicationReview,
    PublicationStatus,
    PublicationSummary,
    RevisionResponse,
    TaxonomyUpdate,
    TranslationCreate,
    TranslationResponse,
    TranslationUpdate,
    WithdrawalCreate,
    WithdrawalDecision,
    WithdrawalListItem,
    WithdrawalResponse,
)
from souplas.schemas.media import AttachedMedia, MediaAttach, MediaPlacement


class EditorialService:
    def __init__(self, auth: AuthService) -> None:
        self.auth = auth
        self.session = auth.session

    @asynccontextmanager
    async def _transaction(self, principal: Principal, permission: str) -> AsyncIterator[None]:
        try:
            async with self.session.begin():
                # Serialize with RBAC revocations, account suspension and session revocation.
                await self.session.scalar(
                    select(User.id).where(User.id == principal.user_id).with_for_update()
                )
                await self.auth.authorize(principal, permission)
                if permission in (P.PUBLICATIONS_PUBLISH, P.PUBLICATIONS_WITHDRAW):
                    if not await self.session.scalar(
                        select(func.souplas_is_super_admin(principal.user_id))
                    ):
                        raise PermissionDenied(permission)
                yield
        except IntegrityError as exc:
            constraint = getattr(getattr(exc.orig, "__cause__", None), "constraint_name", None)
            if constraint in ("uq_editorial_translations_slug", "uq_editorial_live_slug"):
                raise EditorialSlugConflict() from exc
            if constraint in (
                "uq_editorial_media_asset",
                "uq_editorial_media_position",
                "uq_editorial_media_cover",
            ):
                raise MediaError() from exc
            raise

    async def _publication(self, publication_id: uuid.UUID) -> Publication:
        publication = await self.session.scalar(
            select(Publication).where(Publication.id == publication_id).with_for_update()
        )
        if publication is None:
            raise EditorialNotFound()
        return publication

    @staticmethod
    def _mutable(publication: Publication, expected_version: int) -> None:
        if publication.version != expected_version:
            raise EditorialVersionConflict()
        if publication.status not in ("draft", "changes_requested"):
            raise EditorialError()

    @staticmethod
    def _edited(publication: Publication) -> None:
        publication.status = "draft"
        publication.submitted_by = None
        publication.approved_by = None

    async def _translations(self, publication_id: uuid.UUID) -> list[TranslationResponse]:
        rows = await self.session.scalars(
            select(PublicationTranslation)
            .where(PublicationTranslation.publication_id == publication_id)
            .order_by(PublicationTranslation.language)
        )
        return [TranslationResponse.model_validate(row) for row in rows]

    async def _response(self, publication: Publication) -> PublicationResponse:
        translations = await self._translations(publication.id)
        return PublicationResponse(
            id=publication.id,
            title=next(
                translation.title
                for translation in translations
                if translation.language == publication.original_language
            ),
            source_report_id=publication.source_report_id,
            source_report_version=publication.source_report_version,
            created_by=publication.created_by,
            original_language=publication.original_language,
            geographic_scope=publication.geographic_scope,
            category=publication.category,
            topics=publication.topics,
            country_code=publication.country_code,
            department_code=publication.department_code,
            locality=publication.locality,
            legacy_category=publication.legacy_category,
            geography_needs_review=publication.geography_needs_review,
            status=publication.status,
            version=publication.version,
            created_at=publication.created_at,
            updated_at=publication.updated_at,
            languages=[translation.language for translation in translations],
            translations=translations,
            submitted_by=publication.submitted_by,
            approved_by=publication.approved_by,
            published_version=publication.published_version,
            published_at=publication.published_at,
            media=await self._media(publication.id),
        )

    async def _media(self, publication_id: uuid.UUID) -> list[AttachedMedia]:
        rows = await self.session.execute(
            select(PublicationMedia, MediaAsset)
            .join(MediaAsset, MediaAsset.id == PublicationMedia.media_id)
            .where(PublicationMedia.publication_id == publication_id)
            .order_by(PublicationMedia.language, PublicationMedia.position)
        )
        return [
            AttachedMedia(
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
            )
            for placement, asset in rows
        ]

    async def _active_media(self, principal: Principal, media_id: uuid.UUID) -> None:
        asset = await MediaService(self.auth).readable_asset(principal, media_id, lock=True)
        if asset.status != "active":
            raise MediaError()

    async def attach_media(
        self, principal: Principal, publication_id: uuid.UUID, data: MediaAttach
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WRITE):
            publication = await self._publication(publication_id)
            self._mutable(publication, data.expected_version)
            if data.language not in [
                translation.language for translation in await self._translations(publication_id)
            ]:
                raise EditorialNotFound()
            await self._active_media(principal, data.media_id)
            self.session.add(
                PublicationMedia(
                    publication_id=publication_id, **data.model_dump(exclude={"expected_version"})
                )
            )
            publication.version += 1
            self._edited(publication)
            return await self._record(
                principal,
                publication,
                "media.attached",
                media_id=str(data.media_id),
                language=data.language,
            )

    async def update_media(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        language: Language,
        media_id: uuid.UUID,
        data: MediaPlacement,
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WRITE):
            publication = await self._publication(publication_id)
            self._mutable(publication, data.expected_version)
            placement = await self.session.scalar(
                select(PublicationMedia).where(
                    PublicationMedia.publication_id == publication_id,
                    PublicationMedia.media_id == media_id,
                    PublicationMedia.language == language,
                )
            )
            if placement is None:
                raise EditorialNotFound()
            await self._active_media(principal, media_id)
            for field, value in data.model_dump(exclude={"expected_version"}).items():
                setattr(placement, field, value)
            publication.version += 1
            self._edited(publication)
            return await self._record(
                principal, publication, "media.updated", media_id=str(media_id), language=language
            )

    async def detach_media(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        language: Language,
        media_id: uuid.UUID,
        data: PublicationAction,
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WRITE):
            publication = await self._publication(publication_id)
            self._mutable(publication, data.expected_version)
            placement = await self.session.scalar(
                select(PublicationMedia).where(
                    PublicationMedia.publication_id == publication_id,
                    PublicationMedia.media_id == media_id,
                    PublicationMedia.language == language,
                )
            )
            if placement is None:
                raise EditorialNotFound()
            await self.session.delete(placement)
            publication.version += 1
            self._edited(publication)
            return await self._record(
                principal,
                publication,
                "media.detached",
                media_id=str(media_id),
                language=language,
                reason=data.reason,
            )

    async def _record(
        self, principal: Principal, publication: Publication, action: str, **details: Any
    ) -> PublicationResponse:
        await self.session.flush()
        response = await self._response(publication)
        self.session.add(
            PublicationRevision(
                publication_id=publication.id,
                version=publication.version,
                actor_id=principal.user_id,
                snapshot=response.model_dump(mode="json"),
                created_at=self.auth.clock(),
            )
        )
        await self.session.flush()
        self.session.add(
            PublicationEvent(
                publication_id=publication.id,
                version=publication.version,
                actor_id=principal.user_id,
                action=action,
                details=details,
                occurred_at=self.auth.clock(),
            )
        )
        return response

    async def _insert_translation(
        self,
        publication: Publication,
        language: Language,
        *,
        slug: str | None,
        title: str,
        **values: Any,
    ) -> None:
        if slug is None:
            normalized = unicodedata.normalize("NFKD", title.casefold().replace("œ", "oe"))
            plain = "".join(char for char in normalized if not unicodedata.combining(char))
            base = re.sub(r"[^a-z0-9]+", "-", plain).strip("-") or "article"
        else:
            base = slug
        for number in count(1):
            suffix = "" if number == 1 else f"-{number}"
            candidate = base[: 160 - len(suffix)].rstrip("-") + suffix
            if slug is None and await self.session.scalar(
                select(LiveTranslation.id).where(
                    LiveTranslation.language == language, LiveTranslation.slug == candidate
                )
            ):
                continue
            translation_id = await self.session.scalar(
                insert(PublicationTranslation)
                .values(
                    id=uuid.uuid4(),
                    publication_id=publication.id,
                    language=language,
                    slug=candidate,
                    title=title,
                    **values,
                )
                .on_conflict_do_nothing()
                .returning(PublicationTranslation.id)
            )
            if translation_id is not None:
                return
            if slug is not None:
                raise EditorialSlugConflict()

    async def _accepted_report(self, principal: Principal, report_id: uuid.UUID) -> Report:
        await self.auth.authorize(principal, P.REPORTING_READ_ALL)
        # Match reporting's proposal -> report lock order.
        proposal_id = await self.session.scalar(
            select(Report.proposal_id).where(Report.id == report_id)
        )
        if proposal_id is None:
            raise EditorialNotFound()
        await self.session.scalar(
            select(Proposal.id).where(Proposal.id == proposal_id).with_for_update()
        )
        report = await self.session.scalar(
            select(Report).where(Report.id == report_id).with_for_update()
        )
        if report is None:
            raise EditorialNotFound()
        revision = await self.session.scalar(
            select(ReportRevision).where(
                ReportRevision.report_id == report.id, ReportRevision.version == report.version
            )
        )
        if (
            report.status != ReportStatus.ACCEPTED
            or revision is None
            or revision.snapshot.get("status") != ReportStatus.ACCEPTED
        ):
            raise EditorialInvalidReport()
        if await self.session.scalar(
            select(Publication.id).where(Publication.source_report_id == report.id)
        ):
            raise EditorialError()
        return report

    async def create(self, principal: Principal, data: PublicationCreate) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WRITE):
            report = (
                await self._accepted_report(principal, data.source_report_id)
                if data.source_report_id is not None
                else None
            )
            publication = Publication(
                source_report_id=report.id if report else None,
                source_report_version=report.version if report else None,
                created_by=principal.user_id,
                original_language=data.language,
                geographic_scope=data.geographic_scope,
                category=data.category,
                topics=data.topics,
                country_code="HT"
                if data.geographic_scope in ("regional", "national")
                else data.country_code,
                department_code=data.department_code,
                locality=data.locality,
            )
            if publication.country_code and not await self.session.scalar(
                select(Country.code).where(Country.code == publication.country_code)
            ):
                raise EditorialError()
            self.session.add(publication)
            await self.session.flush()
            await self._insert_translation(
                publication,
                data.language,
                slug=data.slug,
                title=data.title,
                excerpt=data.excerpt,
                body=data.body,
                created_by=principal.user_id,
                updated_by=principal.user_id,
            )
            if data.cover_media is not None:
                await self._active_media(principal, data.cover_media.media_id)
                self.session.add(
                    PublicationMedia(
                        publication_id=publication.id,
                        language=data.language,
                        media_id=data.cover_media.media_id,
                        position=0,
                        is_cover=True,
                        alt_text=data.cover_media.alt_text,
                        caption=data.cover_media.caption,
                    )
                )
            return await self._record(
                principal, publication, "publication.created", language=data.language
            )

    async def update_taxonomy(
        self, principal: Principal, publication_id: uuid.UUID, data: TaxonomyUpdate
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WRITE):
            publication = await self._publication(publication_id)
            self._mutable(publication, data.expected_version)
            publication.geographic_scope = data.geographic_scope
            publication.category = data.category
            publication.topics = [str(topic) for topic in data.topics]
            publication.country_code = (
                "HT" if data.geographic_scope in ("regional", "national") else data.country_code
            )
            publication.department_code = data.department_code
            publication.locality = data.locality
            publication.legacy_category = None
            publication.geography_needs_review = False
            if publication.country_code and not await self.session.scalar(
                select(Country.code).where(Country.code == publication.country_code)
            ):
                raise EditorialError()
            publication.version += 1
            self._edited(publication)
            return await self._record(principal, publication, "taxonomy.updated")

    async def get(self, principal: Principal, publication_id: uuid.UUID) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_READ):
            return await self._response(await self._publication(publication_id))

    async def list_publications(
        self,
        principal: Principal,
        language: Language | None,
        source_report_id: uuid.UUID | None,
        limit: int,
        offset: int,
        status: PublicationStatus | None = None,
        geographic_scope: str | None = None,
        category: str | None = None,
        department_code: str | None = None,
        country_code: str | None = None,
        geography_needs_review: bool | None = None,
    ) -> list[PublicationSummary]:
        async with self._transaction(principal, P.PUBLICATIONS_READ):
            query = select(Publication)
            if status is not None:
                query = query.where(Publication.status == status)
            if geographic_scope is not None:
                query = query.where(Publication.geographic_scope == geographic_scope)
            if category is not None:
                query = query.where(Publication.category == category)
            if department_code is not None:
                query = query.where(Publication.department_code == department_code)
            if country_code is not None:
                query = query.where(Publication.country_code == country_code)
            if geography_needs_review is not None:
                query = query.where(Publication.geography_needs_review == geography_needs_review)
            if language is not None:
                query = query.where(
                    exists().where(
                        PublicationTranslation.publication_id == Publication.id,
                        PublicationTranslation.language == language,
                    )
                )
            if source_report_id is not None:
                query = query.where(Publication.source_report_id == source_report_id)
            publications = list(
                await self.session.scalars(
                    query.order_by(Publication.created_at.desc(), Publication.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            # Fetch available languages in one batch, without loading article bodies for a list.
            languages: dict[uuid.UUID, list[str]] = {
                publication.id: [] for publication in publications
            }
            original_languages = {
                publication.id: publication.original_language for publication in publications
            }
            titles: dict[uuid.UUID, str] = {}
            rows = await self.session.execute(
                select(
                    PublicationTranslation.publication_id,
                    PublicationTranslation.language,
                    PublicationTranslation.title,
                )
                .where(PublicationTranslation.publication_id.in_(languages))
                .order_by(PublicationTranslation.language)
            )
            for publication_id, available_language, title in rows:
                languages[publication_id].append(available_language)
                if available_language == original_languages[publication_id]:
                    titles[publication_id] = title
            return [
                PublicationSummary(
                    id=publication.id,
                    title=titles[publication.id],
                    source_report_id=publication.source_report_id,
                    source_report_version=publication.source_report_version,
                    created_by=publication.created_by,
                    original_language=publication.original_language,
                    geographic_scope=publication.geographic_scope,
                    category=publication.category,
                    topics=publication.topics,
                    country_code=publication.country_code,
                    department_code=publication.department_code,
                    locality=publication.locality,
                    legacy_category=publication.legacy_category,
                    geography_needs_review=publication.geography_needs_review,
                    status=publication.status,
                    version=publication.version,
                    created_at=publication.created_at,
                    updated_at=publication.updated_at,
                    languages=languages[publication.id],
                    submitted_by=publication.submitted_by,
                    approved_by=publication.approved_by,
                    published_version=publication.published_version,
                    published_at=publication.published_at,
                )
                for publication in publications
            ]

    async def translation(
        self, principal: Principal, publication_id: uuid.UUID, language: Language
    ) -> TranslationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_READ):
            await self._publication(publication_id)
            translation = await self.session.scalar(
                select(PublicationTranslation).where(
                    PublicationTranslation.publication_id == publication_id,
                    PublicationTranslation.language == language,
                )
            )
            if translation is None:
                raise EditorialNotFound()
            return TranslationResponse.model_validate(translation)

    async def add_translation(
        self, principal: Principal, publication_id: uuid.UUID, data: TranslationCreate
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WRITE):
            publication = await self._publication(publication_id)
            self._mutable(publication, data.expected_version)
            if (
                await self.session.scalar(
                    select(PublicationTranslation.id).where(
                        PublicationTranslation.publication_id == publication.id,
                        PublicationTranslation.language == data.language,
                    )
                )
                is not None
            ):
                raise EditorialError()
            await self._insert_translation(
                publication,
                data.language,
                slug=data.slug,
                title=data.title,
                excerpt=data.excerpt,
                body=data.body,
                created_by=principal.user_id,
                updated_by=principal.user_id,
            )
            publication.version += 1
            self._edited(publication)
            return await self._record(
                principal,
                publication,
                "translation.added",
                language=data.language,
                reason=data.reason,
            )

    async def update_translation(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        language: Language,
        data: TranslationUpdate,
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WRITE):
            publication = await self._publication(publication_id)
            self._mutable(publication, data.expected_version)
            translation = await self.session.scalar(
                select(PublicationTranslation).where(
                    PublicationTranslation.publication_id == publication.id,
                    PublicationTranslation.language == language,
                )
            )
            if translation is None:
                raise EditorialNotFound()
            translation.slug, translation.title, translation.excerpt, translation.body = (
                data.slug,
                data.title,
                data.excerpt,
                data.body,
            )
            translation.updated_by = principal.user_id
            publication.version += 1
            self._edited(publication)
            return await self._record(
                principal, publication, "translation.updated", language=language, reason=data.reason
            )

    async def revisions(
        self, principal: Principal, publication_id: uuid.UUID, limit: int, offset: int
    ) -> list[RevisionResponse]:
        async with self._transaction(principal, P.PUBLICATIONS_READ):
            await self._publication(publication_id)
            rows = await self.session.scalars(
                select(PublicationRevision)
                .where(
                    PublicationRevision.publication_id == publication_id,
                )
                .order_by(PublicationRevision.version)
                .limit(limit)
                .offset(offset)
            )
            return [RevisionResponse.model_validate(row) for row in rows]

    async def revision(
        self, principal: Principal, publication_id: uuid.UUID, version: int
    ) -> RevisionResponse:
        async with self._transaction(principal, P.PUBLICATIONS_READ):
            await self._publication(publication_id)
            revision = await self.session.scalar(
                select(PublicationRevision).where(
                    PublicationRevision.publication_id == publication_id,
                    PublicationRevision.version == version,
                )
            )
            if revision is None:
                raise EditorialNotFound()
            return RevisionResponse.model_validate(revision)

    async def events(
        self, principal: Principal, publication_id: uuid.UUID, limit: int, offset: int
    ) -> list[EventResponse]:
        async with self._transaction(principal, P.PUBLICATIONS_READ):
            await self._publication(publication_id)
            rows = await self.session.scalars(
                select(PublicationEvent)
                .where(
                    PublicationEvent.publication_id == publication_id,
                )
                .order_by(PublicationEvent.version)
                .limit(limit)
                .offset(offset)
            )
            return [EventResponse.model_validate(row) for row in rows]

    @staticmethod
    def _restore_taxonomy(publication: Publication, previous: PublicationResponse) -> None:
        publication.geographic_scope = previous.geographic_scope
        legacy_category = previous.legacy_category
        category = previous.category
        if category in ("vie-locale", "institutions"):
            legacy_category, category = category, None
        publication.category = category
        publication.topics = [str(topic) for topic in previous.topics]
        publication.country_code = (
            "HT" if previous.geographic_scope in ("regional", "national") else previous.country_code
        )
        publication.department_code = previous.department_code
        publication.locality = previous.locality
        publication.legacy_category = legacy_category
        publication.geography_needs_review = (
            previous.geography_needs_review
            or (previous.geographic_scope == "regional" and previous.department_code is None)
            or (previous.geographic_scope is not None and category is None)
        )

    async def restore(
        self, principal: Principal, publication_id: uuid.UUID, data: PublicationRestore
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_RESTORE):
            await self.auth.authorize(principal, P.PUBLICATIONS_WRITE)
            publication = await self._publication(publication_id)
            self._mutable(publication, data.expected_version)
            if data.revision_version == publication.version:
                raise EditorialError()
            revision = await self.session.scalar(
                select(PublicationRevision).where(
                    PublicationRevision.publication_id == publication.id,
                    PublicationRevision.version == data.revision_version,
                )
            )
            if revision is None:
                raise EditorialNotFound()
            previous = PublicationResponse.model_validate(revision.snapshot)
            self._restore_taxonomy(publication, previous)
            for media_id in sorted({media.media_id for media in previous.media}):
                await self._active_media(principal, media_id)
            await self.session.execute(
                delete(PublicationMedia).where(PublicationMedia.publication_id == publication_id)
            )
            await self.session.execute(
                delete(PublicationTranslation).where(
                    PublicationTranslation.publication_id == publication.id
                )
            )
            for translation in previous.translations:
                await self._insert_translation(
                    publication,
                    translation.language,
                    slug=translation.slug,
                    title=translation.title,
                    excerpt=translation.excerpt,
                    body=translation.body,
                    created_by=translation.created_by,
                    updated_by=principal.user_id,
                    created_at=translation.created_at,
                    updated_at=self.auth.clock(),
                )
            for media in previous.media:
                self.session.add(
                    PublicationMedia(
                        publication_id=publication_id,
                        **media.model_dump(
                            include={
                                "media_id",
                                "language",
                                "position",
                                "is_cover",
                                "alt_text",
                                "caption",
                            }
                        ),
                    )
                )
            publication.version += 1
            self._edited(publication)
            return await self._record(
                principal,
                publication,
                "publication.restored",
                restored_version=data.revision_version,
                reason=data.reason,
            )

    async def submit(
        self, principal: Principal, publication_id: uuid.UUID, expected_version: int
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_SUBMIT):
            publication = await self._publication(publication_id)
            self._mutable(publication, expected_version)
            translations = await self._translations(publication.id)
            if (
                publication.geography_needs_review
                or publication.category is None
                or not translations
                or any(not item.excerpt.strip() or not item.body.strip() for item in translations)
            ):
                raise EditorialIncompleteDraft()
            publication.status = "submitted"
            publication.submitted_by = principal.user_id
            publication.approved_by = None
            publication.version += 1
            return await self._record(principal, publication, "publication.submitted")

    async def review(
        self, principal: Principal, publication_id: uuid.UUID, data: PublicationReview
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_REVIEW):
            publication = await self._publication(publication_id)
            if publication.version != data.expected_version:
                raise EditorialVersionConflict()
            if publication.status != "submitted":
                raise EditorialError()
            contributor = await self.session.scalar(
                select(PublicationEvent.id)
                .where(
                    PublicationEvent.publication_id == publication.id,
                    PublicationEvent.actor_id == principal.user_id,
                    PublicationEvent.action.in_(
                        (
                            "publication.created",
                            "translation.added",
                            "translation.updated",
                            "publication.restored",
                            "media.attached",
                            "media.updated",
                            "media.detached",
                        )
                    ),
                )
                .limit(1)
            )
            self_review = (
                principal.user_id in (publication.created_by, publication.submitted_by)
                or contributor is not None
            )
            if self_review and not await has_permission(
                self.session, principal.user_id, P.SUPER_ADMIN_MANAGE
            ):
                raise PermissionDenied()
            if data.decision == "request_changes" and data.reason is None:
                raise EditorialError()
            publication.status = "approved" if data.decision == "approve" else "changes_requested"
            publication.approved_by = principal.user_id if data.decision == "approve" else None
            publication.version += 1
            return await self._record(
                principal,
                publication,
                "publication." + publication.status,
                reason=data.reason,
                **({"super_admin_override": True} if self_review else {}),
            )

    async def publish(
        self, principal: Principal, publication_id: uuid.UUID, expected_version: int
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_PUBLISH):
            publication = await self._publication(publication_id)
            if publication.version != expected_version:
                raise EditorialVersionConflict()
            if publication.status != "approved" or publication.approved_by is None:
                raise EditorialError()
            revision = await self.session.scalar(
                select(PublicationRevision).where(
                    PublicationRevision.publication_id == publication.id,
                    PublicationRevision.version == publication.version,
                )
            )
            if revision is None or revision.snapshot.get("status") != "approved":
                raise EditorialError()
            approved = PublicationResponse.model_validate(revision.snapshot)
            for media_id in sorted({media.media_id for media in approved.media}):
                await self._active_media(principal, media_id)
            await self.session.execute(
                delete(LiveMedia).where(LiveMedia.publication_id == publication.id)
            )
            await self.session.execute(
                delete(LiveTranslation).where(LiveTranslation.publication_id == publication.id)
            )
            for translation in approved.translations:
                inserted = await self.session.scalar(
                    insert(LiveTranslation)
                    .values(
                        id=uuid.uuid4(),
                        publication_id=publication.id,
                        version=revision.version,
                        language=translation.language,
                        slug=translation.slug,
                        title=translation.title,
                        excerpt=translation.excerpt,
                        body=translation.body,
                    )
                    .on_conflict_do_nothing()
                    .returning(LiveTranslation.id)
                )
                if inserted is None:
                    raise EditorialSlugConflict()
            for media in approved.media:
                self.session.add(
                    LiveMedia(
                        publication_id=publication.id,
                        version=revision.version,
                        **media.model_dump(
                            include={
                                "media_id",
                                "language",
                                "position",
                                "is_cover",
                                "alt_text",
                                "caption",
                            }
                        ),
                    )
                )
            publication.published_version = revision.version
            publication.published_at = self.auth.clock()
            publication.status = "published"
            publication.version += 1
            return await self._record(
                principal, publication, "publication.published", approved_version=revision.version
            )

    async def reopen(
        self, principal: Principal, publication_id: uuid.UUID, data: PublicationAction
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_REOPEN):
            publication = await self._publication(publication_id)
            if publication.version != data.expected_version:
                raise EditorialVersionConflict()
            if publication.status not in ("approved", "published", "withdrawn"):
                raise EditorialError()
            self._edited(publication)
            publication.version += 1
            return await self._record(
                principal, publication, "publication.reopened", reason=data.reason
            )

    async def withdraw(
        self, principal: Principal, publication_id: uuid.UUID, data: PublicationAction
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WITHDRAW):
            publication = await self._publication(publication_id)
            public_version = self._live_version(publication, data.expected_version)
            pending = await self._pending_withdrawal(publication_id)
            if pending is not None:
                self._decide(pending, principal, "accepted", data.reason, public_version)
            return await self._archive(principal, publication, data.reason)

    @staticmethod
    def _live_version(publication: Publication, expected_version: int) -> int:
        if publication.version != expected_version:
            raise EditorialVersionConflict()
        if publication.published_version is None:
            raise EditorialError()
        return publication.published_version

    async def _archive(
        self, principal: Principal, publication: Publication, reason: str
    ) -> PublicationResponse:
        public_version = publication.published_version
        selection = await self.session.scalar(
            select(HomepageSelection).where(HomepageSelection.id == 1).with_for_update()
        )
        if selection is not None and publication.id in selection.publication_ids:
            selection.publication_ids = [
                identifier
                for identifier in selection.publication_ids
                if identifier != publication.id
            ]
            selection.version += 1
            self.session.add(
                HomepageSelectionEvent(
                    version=selection.version,
                    actor_id=principal.user_id,
                    publication_ids=selection.publication_ids,
                )
            )
        await self.session.execute(
            delete(LiveMedia).where(LiveMedia.publication_id == publication.id)
        )
        await self.session.execute(
            delete(LiveTranslation).where(LiveTranslation.publication_id == publication.id)
        )
        publication.published_version = None
        publication.published_at = None
        publication.approved_by = None
        publication.submitted_by = None
        publication.status = "withdrawn"
        publication.version += 1
        return await self._record(
            principal,
            publication,
            "publication.withdrawn",
            reason=reason,
            withdrawn_version=public_version,
        )

    async def _pending_withdrawal(self, publication_id: uuid.UUID) -> WithdrawalRequest | None:
        return await self.session.scalar(
            select(WithdrawalRequest).where(
                WithdrawalRequest.publication_id == publication_id,
                WithdrawalRequest.status == "pending",
            )
        )

    def _decide(
        self,
        request: WithdrawalRequest,
        principal: Principal,
        status: str,
        reason: str,
        public_version: int,
    ) -> None:
        request.status = status
        request.decided_by = principal.user_id
        request.decided_at = self.auth.clock()
        request.decision_reason = reason
        request.decision_public_version = public_version

    async def request_withdrawal(
        self, principal: Principal, publication_id: uuid.UUID, data: WithdrawalCreate
    ) -> WithdrawalResponse:
        async with self._transaction(principal, P.PUBLICATIONS_REQUEST_WITHDRAWAL):
            publication = await self._publication(publication_id)
            existing = await self.session.get(WithdrawalRequest, (publication_id, data.request_id))
            if existing is not None:
                if existing.requested_by != principal.user_id or existing.reason != data.reason:
                    raise EditorialError()
                return WithdrawalResponse.model_validate(existing)
            public_version = self._live_version(publication, data.expected_version)
            if await self._pending_withdrawal(publication_id) is not None:
                raise EditorialError()
            request = WithdrawalRequest(
                publication_id=publication_id,
                id=data.request_id,
                public_version=public_version,
                requested_by=principal.user_id,
                requested_at=self.auth.clock(),
                reason=data.reason,
                status="pending",
            )
            self.session.add(request)
            await self.session.flush()
            return WithdrawalResponse.model_validate(request)

    async def decide_withdrawal(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        request_id: uuid.UUID,
        data: WithdrawalDecision,
    ) -> WithdrawalResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WITHDRAW):
            publication = await self._publication(publication_id)
            request = await self.session.get(WithdrawalRequest, (publication_id, request_id))
            if request is None:
                raise EditorialNotFound()
            status = "accepted" if data.decision == "accept" else "refused"
            if request.status != "pending":
                if (request.status, request.decided_by, request.decision_reason) != (
                    status,
                    principal.user_id,
                    data.reason,
                ):
                    raise EditorialError()
                return WithdrawalResponse.model_validate(request)
            public_version = self._live_version(publication, data.expected_version)
            self._decide(request, principal, status, data.reason, public_version)
            if data.decision == "accept":
                await self._archive(principal, publication, data.reason)
            return WithdrawalResponse.model_validate(request)

    async def withdrawals(
        self,
        principal: Principal,
        publication_id: uuid.UUID | None,
        status: str | None,
        limit: int,
        offset: int,
    ) -> list[WithdrawalListItem]:
        async with self._transaction(principal, P.PUBLICATIONS_REQUEST_WITHDRAWAL):
            query = (
                select(WithdrawalRequest, PublicationTranslation.title)
                .join(Publication, Publication.id == WithdrawalRequest.publication_id)
                .join(
                    PublicationTranslation,
                    (PublicationTranslation.publication_id == Publication.id)
                    & (PublicationTranslation.language == Publication.original_language),
                )
            )
            if publication_id is not None:
                query = query.where(WithdrawalRequest.publication_id == publication_id)
            if status is not None:
                query = query.where(WithdrawalRequest.status == status)
            rows = await self.session.execute(
                query.order_by(
                    WithdrawalRequest.requested_at.desc(),
                    WithdrawalRequest.publication_id,
                    WithdrawalRequest.id,
                )
                .limit(limit)
                .offset(offset)
            )
            return [
                WithdrawalListItem(
                    publication_title=title,
                    **WithdrawalResponse.model_validate(request).model_dump(),
                )
                for request, title in rows
            ]
