import asyncio
import re
import unicodedata
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from itertools import count
from typing import Any

from sqlalchemy import delete, exists, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.editorial.errors import (
    EditorialError,
    EditorialIncompleteDraft,
    EditorialInvalidContent,
    EditorialInvalidReport,
    EditorialNotFound,
    EditorialSlugConflict,
    EditorialVersionConflict,
)
from souplas.domains.editorial.release_content import content_fingerprint
from souplas.domains.identity.rbac import PermissionCode as P
from souplas.domains.identity.rbac import PermissionDenied, get_permissions, has_permission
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
    TranslationWorkflow,
    WithdrawalRequest,
)
from souplas.models.identity import User, UserProfile
from souplas.models.media import LiveMedia, MediaAsset, PublicationMedia
from souplas.models.reporting import Proposal, Report, ReportRevision, ReportStatus
from souplas.schemas.editorial import (
    AssignedTranslationResponse,
    DirectPublish,
    EditorialNotification,
    EventResponse,
    Language,
    PublicationAction,
    PublicationCreate,
    PublicationPublish,
    PublicationReleasePlan,
    PublicationResponse,
    PublicationRestore,
    PublicationReview,
    PublicationStatus,
    PublicationSummary,
    ReleasedLanguage,
    ReleaseLanguage,
    RevisionResponse,
    RichContentFields,
    SignatureUpdate,
    TaxonomyUpdate,
    TranslationAssignment,
    TranslationCreate,
    TranslationResponse,
    TranslationReview,
    TranslationUpdate,
    TranslationWorkflowResponse,
    WithdrawalCreate,
    WithdrawalDecision,
    WithdrawalListItem,
    WithdrawalResponse,
)
from souplas.schemas.media import AttachedMedia, MediaAttach, MediaPlacement
from souplas.schemas.rich_text import RichDocument


class EditorialService:
    def __init__(self, auth: AuthService) -> None:
        self.auth = auth
        self.session = auth.session

    @asynccontextmanager
    async def _transaction(
        self, principal: Principal, permission: str | None
    ) -> AsyncIterator[None]:
        try:
            async with (
                self.session.begin_nested()
                if self.session.in_transaction()
                else self.session.begin()
            ):
                # Serialize with RBAC revocations, account suspension and session revocation.
                await self.session.scalar(
                    select(User.id).where(User.id == principal.user_id).with_for_update()
                )
                if permission is not None:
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

    async def _publication(
        self,
        publication_id: uuid.UUID,
        *,
        principal: Principal,
        assigned_language: str | None = None,
    ) -> Publication:
        publication = await self.session.scalar(
            select(Publication).where(Publication.id == publication_id).with_for_update()
        )
        if publication is None:
            raise EditorialNotFound()
        if (
            publication.created_by != principal.user_id
            and not await has_permission(self.session, principal.user_id, P.PUBLICATIONS_REVIEW)
            and not await has_permission(self.session, principal.user_id, P.SUPER_ADMIN_MANAGE)
        ):
            if assigned_language is None:
                raise PermissionDenied(P.PUBLICATIONS_READ)
            workflow = await self._workflow(publication_id, assigned_language)
            if workflow.assigned_to != principal.user_id:
                raise PermissionDenied(P.TRANSLATIONS_READ_ASSIGNED)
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

    async def _workflow(self, publication_id: uuid.UUID, language: str) -> TranslationWorkflow:
        workflow = await self.session.scalar(
            select(TranslationWorkflow).where(
                TranslationWorkflow.publication_id == publication_id,
                TranslationWorkflow.language == language,
            )
        )
        if workflow is None:
            raise EditorialNotFound()
        return workflow

    async def _workflows(self, publication_id: uuid.UUID) -> list[TranslationWorkflowResponse]:
        rows = await self.session.scalars(
            select(TranslationWorkflow)
            .where(TranslationWorkflow.publication_id == publication_id)
            .order_by(TranslationWorkflow.language)
        )
        return [TranslationWorkflowResponse.model_validate(row) for row in rows]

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
            signature=publication.signature,
            first_published_at=publication.first_published_at,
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
            translation_workflows=await self._workflows(publication.id),
            submitted_by=publication.submitted_by,
            approved_by=publication.approved_by,
            published_version=publication.published_version,
            published_at=publication.published_at,
            media=await self._media(publication.id),
            editor_display_name=await self.session.scalar(
                select(UserProfile.display_name).where(
                    UserProfile.user_id == publication.created_by
                )
            ),
            reporter_display_name=await self.session.scalar(
                select(UserProfile.display_name)
                .join(Report, Report.created_by == UserProfile.user_id)
                .where(Report.id == publication.source_report_id)
            )
            if publication.source_report_id
            else None,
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
            publication = await self._publication(publication_id, principal=principal)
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
            publication = await self._publication(publication_id, principal=principal)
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
            publication = await self._publication(publication_id, principal=principal)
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

    @staticmethod
    def _content_values(
        data: RichContentFields, current: PublicationTranslation | None = None
    ) -> dict[str, Any]:
        body = str(getattr(data, "body", ""))
        document = data.body_document
        if (
            current is not None
            and "body_document" not in data.model_fields_set
            and body == current.body
        ):
            document = (
                RichDocument.model_validate(current.body_document)
                if current.body_document
                else None
            )
        references = (
            data.public_references
            if current is None or "public_references" in data.model_fields_set
            else current.public_references
        )
        reference_document = data.references_document
        if (
            current is not None
            and "references_document" not in data.model_fields_set
            and references == current.public_references
        ):
            reference_document = (
                RichDocument.model_validate(current.references_document)
                if current.references_document
                else None
            )

        def plain_only(doc: RichDocument) -> bool:
            return all(
                node["type"] == "paragraph"
                and all(
                    child["type"] == "hardBreak"
                    or child["type"] == "text"
                    and not child.get("marks")
                    for child in node.get("content", [])
                )
                for node in doc.content
            )

        if (
            current is not None
            and current.body_document is None
            and document is not None
            and document.plain_text() == current.body
            and plain_only(document)
        ):
            body = document.plain_text()
            document = None
        if (
            current is not None
            and current.references_document is None
            and reference_document is not None
            and reference_document.plain_text() == current.public_references
            and plain_only(reference_document)
        ):
            references = reference_document.plain_text()
            reference_document = None
        return {
            "body": document.plain_text() if document is not None else body,
            "body_document": document.model_dump(mode="json") if document is not None else None,
            "public_references": reference_document.plain_text()
            if reference_document is not None
            else references.strip(),
            "references_document": reference_document.model_dump(mode="json")
            if reference_document is not None
            else None,
        }

    async def _assigned_asset(
        self, principal: Principal, publication: Publication, language: str, media_id: uuid.UUID
    ) -> MediaAsset:
        workflow = await self._workflow(publication.id, language)
        if workflow.assigned_to != principal.user_id or workflow.source_version is None:
            raise PermissionDenied(P.TRANSLATIONS_READ_ASSIGNED)
        await self.auth.authorize(principal, P.TRANSLATIONS_READ_ASSIGNED)
        linked = await self.session.scalar(
            select(PublicationMedia.id).where(
                PublicationMedia.publication_id == publication.id,
                PublicationMedia.language == language,
                PublicationMedia.media_id == media_id,
            )
        )
        source = await self.session.scalar(
            select(PublicationRevision).where(
                PublicationRevision.publication_id == publication.id,
                PublicationRevision.version == workflow.source_version,
            )
        )
        referenced = source is not None and any(
            m["media_id"] == str(media_id) and m["language"] == publication.original_language
            for m in source.snapshot.get("media", [])
        )
        if not linked and not referenced:
            raise PermissionDenied(P.TRANSLATIONS_READ_ASSIGNED)
        asset = await self.session.scalar(
            select(MediaAsset).where(MediaAsset.id == media_id).with_for_update()
        )
        if asset is None or asset.status != "active":
            raise MediaError()
        return asset

    async def assigned_media_content(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        language: Language,
        media_id: uuid.UUID,
    ) -> tuple[bytes, str]:
        async with self._transaction(principal, P.TRANSLATIONS_READ_ASSIGNED):
            publication = await self._publication(
                publication_id, principal=principal, assigned_language=language
            )
            asset = await self._assigned_asset(principal, publication, language, media_id)
            data = await asyncio.to_thread(
                MediaService(self.auth).storage.read,
                asset.storage_key,
                asset.sha256,
                asset.size_bytes,
            )
            return data, asset.content_type

    async def _sync_document_media(
        self,
        principal: Principal,
        publication: Publication,
        language: Language,
        document: dict[str, Any] | None,
    ) -> None:
        if document is None:
            return
        images = RichDocument.model_validate(document).images()
        if len(images) > 20 or len({i["media_id"] for i in images}) != len(images):
            raise EditorialInvalidContent()
        placements = list(
            await self.session.scalars(
                select(PublicationMedia).where(
                    PublicationMedia.publication_id == publication.id,
                    PublicationMedia.language == language,
                )
            )
        )
        used = {p.position for p in placements}
        for image in images:
            media_id = uuid.UUID(image["media_id"])
            if await has_permission(
                self.session, principal.user_id, P.MEDIA_READ_ALL
            ) or await has_permission(self.session, principal.user_id, P.MEDIA_READ_OWN):
                await self._active_media(principal, media_id)
            else:
                await self._assigned_asset(principal, publication, language, media_id)
            placement = next((p for p in placements if p.media_id == media_id), None)
            if placement is not None and placement.is_cover:
                raise EditorialInvalidContent()
            if placement is None:
                position = next((i for i in range(20) if i not in used), None)
                if position is None:
                    raise EditorialInvalidContent()
                used.add(position)
                placement = PublicationMedia(
                    publication_id=publication.id,
                    language=language,
                    media_id=media_id,
                    position=position,
                    is_cover=False,
                )
                self.session.add(placement)
                placements.append(placement)
            placement.alt_text = image["alt"].strip()
            placement.caption = image.get("caption") or None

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
                signature=await self.session.scalar(
                    select(UserProfile.display_name).where(
                        UserProfile.user_id == (report.created_by if report else principal.user_id)
                    )
                ),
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
                **self._content_values(data),
                created_by=principal.user_id,
                updated_by=principal.user_id,
            )
            self.session.add(
                TranslationWorkflow(publication_id=publication.id, language=data.language)
            )
            await self.session.flush()
            await self._sync_document_media(
                principal, publication, data.language, self._content_values(data)["body_document"]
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

    @staticmethod
    def _mark_public_content(
        workflow: TranslationWorkflow, approved: PublicationResponse, now: datetime
    ) -> None:
        fingerprint = content_fingerprint(approved.model_dump(mode="json"), workflow.language)
        if workflow.content_fingerprint is not None and workflow.content_fingerprint != fingerprint:
            workflow.public_updated_at = now
        workflow.content_fingerprint = fingerprint

    async def update_signature(
        self, principal: Principal, publication_id: uuid.UUID, data: SignatureUpdate
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WRITE):
            publication = await self._publication(publication_id, principal=principal)
            self._mutable(publication, data.expected_version)
            if publication.signature == data.signature:
                return await self._response(publication)
            previous = publication.signature
            publication.signature = data.signature
            self._edited(publication)
            publication.version += 1
            return await self._record(
                principal,
                publication,
                "publication.signature_updated",
                previous_signature=previous,
                signature=data.signature,
                reason=data.reason,
            )

    async def update_taxonomy(
        self, principal: Principal, publication_id: uuid.UUID, data: TaxonomyUpdate
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WRITE):
            publication = await self._publication(publication_id, principal=principal)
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
            return await self._response(
                await self._publication(publication_id, principal=principal)
            )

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
        mine: bool = False,
        live: bool | None = None,
    ) -> list[PublicationSummary]:
        async with self._transaction(principal, P.PUBLICATIONS_READ):
            query = select(Publication)
            if mine:
                query = query.where(Publication.created_by == principal.user_id)
            if not await has_permission(self.session, principal.user_id, P.PUBLICATIONS_REVIEW):
                if not await has_permission(self.session, principal.user_id, P.SUPER_ADMIN_MANAGE):
                    query = query.where(Publication.created_by == principal.user_id)
            if status is not None:
                query = query.where(Publication.status == status)
            if live is not None:
                query = query.where(
                    Publication.published_version.is_not(None)
                    if live
                    else Publication.published_version.is_(None)
                )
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
                    signature=publication.signature,
                    first_published_at=publication.first_published_at,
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
            await self._publication(publication_id, principal=principal)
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
            publication = await self._publication(publication_id, principal=principal)
            if publication.version != data.expected_version:
                raise EditorialVersionConflict()
            if publication.status == "withdrawn":
                raise EditorialError()
            if data.language == publication.original_language:
                raise EditorialError()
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
                **self._content_values(data),
                created_by=principal.user_id,
                updated_by=principal.user_id,
            )
            self.session.add(
                TranslationWorkflow(publication_id=publication.id, language=data.language)
            )
            await self.session.flush()
            await self._sync_document_media(
                principal, publication, data.language, self._content_values(data)["body_document"]
            )
            publication.version += 1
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
            publication = await self._publication(publication_id, principal=principal)
            workflow = await self._workflow(publication_id, language)
            if language == publication.original_language:
                await self.auth.authorize(principal, P.PUBLICATIONS_WRITE)
                self._mutable(publication, data.expected_version)
            else:
                if publication.version != data.expected_version:
                    raise EditorialVersionConflict()
                if workflow.status not in ("draft", "changes_requested", "published", "withdrawn"):
                    raise EditorialError()
            translation = await self.session.scalar(
                select(PublicationTranslation).where(
                    PublicationTranslation.publication_id == publication.id,
                    PublicationTranslation.language == language,
                )
            )
            if translation is None:
                raise EditorialNotFound()
            if workflow.first_published_at is not None and data.slug != translation.slug:
                raise EditorialError()
            values = {
                "slug": data.slug,
                "title": data.title,
                "excerpt": data.excerpt,
                **self._content_values(data, translation),
            }
            if all(getattr(translation, key) == value for key, value in values.items()):
                return await self._response(publication)
            await self._sync_document_media(
                principal, publication, language, values["body_document"]
            )
            for key, value in values.items():
                setattr(translation, key, value)
            translation.updated_by = principal.user_id
            workflow.status = "draft"
            workflow.submitted_by = None
            workflow.approved_by = None
            workflow.approved_version = None
            publication.version += 1
            if language == publication.original_language:
                workflow.status = "draft"
                self._edited(publication)
            return await self._record(
                principal, publication, "translation.updated", language=language, reason=data.reason
            )

    async def _assigned_view(
        self, publication: Publication, workflow: TranslationWorkflow
    ) -> AssignedTranslationResponse:
        if workflow.source_version is None:
            raise EditorialError()
        revision = await self.session.scalar(
            select(PublicationRevision).where(
                PublicationRevision.publication_id == publication.id,
                PublicationRevision.version == workflow.source_version,
            )
        )
        if revision is None:
            raise EditorialNotFound()
        reference = next(
            (
                item
                for item in PublicationResponse.model_validate(revision.snapshot).translations
                if item.language == publication.original_language
            ),
            None,
        )
        translation = await self.session.scalar(
            select(PublicationTranslation).where(
                PublicationTranslation.publication_id == publication.id,
                PublicationTranslation.language == workflow.language,
            )
        )
        if translation is None or reference is None:
            raise EditorialNotFound()
        return AssignedTranslationResponse(
            publication_id=publication.id,
            version=publication.version,
            translation=TranslationResponse.model_validate(translation),
            reference=reference,
            workflow=TranslationWorkflowResponse.model_validate(workflow),
            media=[m for m in await self._media(publication.id) if m.language == workflow.language],
            reference_media=[
                m
                for m in PublicationResponse.model_validate(revision.snapshot).media
                if m.language == publication.original_language
            ],
        )

    async def assigned_translation(
        self, principal: Principal, publication_id: uuid.UUID, language: Language
    ) -> AssignedTranslationResponse:
        async with self._transaction(principal, P.TRANSLATIONS_READ_ASSIGNED):
            publication = await self._publication(
                publication_id, principal=principal, assigned_language=language
            )
            workflow = await self._workflow(publication_id, language)
            if workflow.assigned_to != principal.user_id:
                raise PermissionDenied(P.TRANSLATIONS_READ_ASSIGNED)
            return await self._assigned_view(publication, workflow)

    async def assigned_translations(
        self, principal: Principal
    ) -> list[AssignedTranslationResponse]:
        async with self._transaction(principal, P.TRANSLATIONS_READ_ASSIGNED):
            rows = await self.session.scalars(
                select(TranslationWorkflow)
                .where(
                    TranslationWorkflow.assigned_to == principal.user_id,
                )
                .order_by(TranslationWorkflow.publication_id, TranslationWorkflow.language)
            )
            result: list[AssignedTranslationResponse] = []
            for workflow in rows:
                publication = await self._publication(
                    workflow.publication_id,
                    principal=principal,
                    assigned_language=workflow.language,
                )
                result.append(await self._assigned_view(publication, workflow))
            return result

    async def update_assigned_translation(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        language: Language,
        data: TranslationUpdate,
    ) -> AssignedTranslationResponse:
        async with self._transaction(principal, P.TRANSLATIONS_WRITE_ASSIGNED):
            publication = await self._publication(
                publication_id, principal=principal, assigned_language=language
            )
            if publication.version != data.expected_version:
                raise EditorialVersionConflict()
            workflow = await self._workflow(publication_id, language)
            if (
                language == publication.original_language
                or workflow.assigned_to != principal.user_id
                or workflow.status not in ("draft", "changes_requested", "published", "withdrawn")
            ):
                raise PermissionDenied(P.TRANSLATIONS_WRITE_ASSIGNED)
            translation = await self.session.scalar(
                select(PublicationTranslation).where(
                    PublicationTranslation.publication_id == publication_id,
                    PublicationTranslation.language == language,
                )
            )
            if translation is None:
                raise EditorialNotFound()
            if workflow.first_published_at is not None and data.slug != translation.slug:
                raise EditorialError()
            values = {
                "slug": data.slug,
                "title": data.title,
                "excerpt": data.excerpt,
                **self._content_values(data, translation),
            }
            if all(getattr(translation, key) == value for key, value in values.items()):
                return await self._assigned_view(publication, workflow)
            await self._sync_document_media(
                principal, publication, language, values["body_document"]
            )
            for key, value in values.items():
                setattr(translation, key, value)
            translation.updated_by = principal.user_id
            workflow.status = "draft"
            workflow.submitted_by = None
            workflow.approved_by = None
            workflow.approved_version = None
            publication.version += 1
            await self._record(
                principal, publication, "translation.updated", language=language, reason=data.reason
            )
            return await self._assigned_view(publication, workflow)

    async def assign_translation(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        language: Language,
        data: TranslationAssignment,
    ) -> PublicationResponse:
        async with self._transaction(principal, P.TRANSLATIONS_ASSIGN):
            publication = await self._publication(publication_id, principal=principal)
            if publication.version != data.expected_version:
                raise EditorialVersionConflict()
            if language == publication.original_language or publication.status == "withdrawn":
                raise EditorialError()
            original = await self._workflow(publication_id, publication.original_language)
            if data.source_version not in (original.approved_version, original.published_version):
                raise EditorialError()
            if not await has_permission(
                self.session, data.assigned_to, P.TRANSLATIONS_READ_ASSIGNED
            ):
                raise PermissionDenied(P.TRANSLATIONS_READ_ASSIGNED)
            workflow = await self._workflow(publication_id, language)
            if workflow.status in ("submitted", "approved"):
                raise EditorialError()
            if workflow.status == "rejected":
                raise EditorialError()
            workflow.assigned_to = data.assigned_to
            workflow.source_version = data.source_version
            workflow.instructions = data.instructions
            workflow.due_at = data.due_at
            publication.version += 1
            return await self._record(
                principal,
                publication,
                "translation.assigned",
                language=language,
                assigned_to=str(data.assigned_to),
                source_version=data.source_version,
            )

    async def submit_translation(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        language: Language,
        expected_version: int,
    ) -> AssignedTranslationResponse:
        async with self._transaction(principal, P.TRANSLATIONS_SUBMIT_ASSIGNED):
            publication = await self._publication(
                publication_id, principal=principal, assigned_language=language
            )
            if publication.version != expected_version:
                raise EditorialVersionConflict()
            if language == publication.original_language:
                raise EditorialError()
            workflow = await self._workflow(publication_id, language)
            if workflow.assigned_to != principal.user_id or workflow.source_version is None:
                raise PermissionDenied(P.TRANSLATIONS_SUBMIT_ASSIGNED)
            if workflow.status not in ("draft", "changes_requested"):
                raise EditorialError()
            translation = await self.session.scalar(
                select(PublicationTranslation).where(
                    PublicationTranslation.publication_id == publication_id,
                    PublicationTranslation.language == language,
                )
            )
            if (
                translation is None
                or not translation.excerpt.strip()
                or not translation.body.strip()
                or not translation.public_references.strip()
            ):
                raise EditorialIncompleteDraft()
            workflow.status = "submitted"
            workflow.submitted_by = principal.user_id
            workflow.approved_by = None
            workflow.approved_version = None
            publication.version += 1
            await self._record(principal, publication, "translation.submitted", language=language)
            return await self._assigned_view(publication, workflow)

    async def review_translation(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        language: Language,
        data: TranslationReview,
    ) -> PublicationResponse:
        async with self._transaction(principal, P.TRANSLATIONS_REVIEW):
            publication = await self._publication(publication_id, principal=principal)
            if publication.version != data.expected_version:
                raise EditorialVersionConflict()
            if language == publication.original_language:
                raise EditorialError()
            workflow = await self._workflow(publication_id, language)
            if workflow.status != "submitted":
                raise EditorialError()
            translation = await self.session.scalar(
                select(PublicationTranslation).where(
                    PublicationTranslation.publication_id == publication_id,
                    PublicationTranslation.language == language,
                )
            )
            if translation is None:
                raise EditorialNotFound()
            self_review = principal.user_id in (
                workflow.assigned_to,
                workflow.submitted_by,
                translation.created_by,
                translation.updated_by,
            )
            signature_contributor = await self.session.scalar(
                select(PublicationEvent.id)
                .where(
                    PublicationEvent.publication_id == publication_id,
                    PublicationEvent.actor_id == principal.user_id,
                    PublicationEvent.action == "publication.signature_updated",
                )
                .limit(1)
            )
            self_review = self_review or signature_contributor is not None
            if self_review and not await has_permission(
                self.session, principal.user_id, P.SUPER_ADMIN_MANAGE
            ):
                raise PermissionDenied()
            if data.decision in ("request_changes", "reject") and data.reason is None:
                raise EditorialError()
            workflow.status = {
                "approve": "approved",
                "request_changes": "changes_requested",
                "reject": "rejected",
            }[data.decision]
            workflow.approved_by = principal.user_id if data.decision == "approve" else None
            workflow.approved_version = publication.version if data.decision == "approve" else None
            publication.version += 1
            return await self._record(
                principal,
                publication,
                "translation." + workflow.status,
                language=language,
                reason=data.reason,
                **(
                    {"approved_version": workflow.approved_version}
                    if data.decision == "approve"
                    else {}
                ),
                **({"super_admin_override": True} if self_review else {}),
            )

    async def reopen_translation(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        language: Language,
        data: PublicationAction,
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_REOPEN):
            if not await has_permission(self.session, principal.user_id, P.SUPER_ADMIN_MANAGE):
                raise PermissionDenied(P.SUPER_ADMIN_MANAGE)
            publication = await self._publication(publication_id, principal=principal)
            if publication.version != data.expected_version:
                raise EditorialVersionConflict()
            if language == publication.original_language:
                raise EditorialError()
            workflow = await self._workflow(publication_id, language)
            if workflow.status != "rejected":
                raise EditorialError()
            workflow.status = "draft"
            workflow.submitted_by = None
            workflow.approved_by = None
            workflow.approved_version = None
            publication.version += 1
            return await self._record(
                principal,
                publication,
                "translation.reopened",
                language=language,
                reason=data.reason,
            )

    async def publish_translation(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        language: Language,
        expected_version: int,
        *,
        release_details: dict[str, Any] | None = None,
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_PUBLISH):
            publication = await self._publication(publication_id, principal=principal)
            if publication.version != expected_version:
                raise EditorialVersionConflict()
            if language == publication.original_language or publication.published_version is None:
                raise EditorialError()
            workflow = await self._workflow(publication_id, language)
            if workflow.status != "approved" or workflow.approved_version is None:
                raise EditorialError()
            revision = await self.session.scalar(
                select(PublicationRevision).where(
                    PublicationRevision.publication_id == publication_id,
                    PublicationRevision.version == workflow.approved_version,
                )
            )
            if revision is None:
                raise EditorialError()
            approved = PublicationResponse.model_validate(revision.snapshot)
            translation = next(
                (item for item in approved.translations if item.language == language), None
            )
            if translation is None:
                raise EditorialError()
            media = [item for item in approved.media if item.language == language]
            for media_id in sorted({item.media_id for item in media}):
                await self._active_media(principal, media_id)
            await self.session.execute(
                delete(LiveMedia).where(
                    LiveMedia.publication_id == publication_id, LiveMedia.language == language
                )
            )
            await self.session.execute(
                delete(LiveTranslation).where(
                    LiveTranslation.publication_id == publication_id,
                    LiveTranslation.language == language,
                )
            )
            inserted = await self.session.scalar(
                insert(LiveTranslation)
                .values(
                    id=uuid.uuid4(),
                    publication_id=publication_id,
                    version=revision.version,
                    language=language,
                    slug=translation.slug,
                    title=translation.title,
                    excerpt=translation.excerpt,
                    body=translation.body,
                    body_document=translation.body_document,
                    public_references=translation.public_references,
                    references_document=translation.references_document,
                    signature=approved.signature,
                )
                .on_conflict_do_nothing()
                .returning(LiveTranslation.id)
            )
            if inserted is None:
                raise EditorialSlugConflict()
            for item in media:
                self.session.add(
                    LiveMedia(
                        publication_id=publication_id,
                        version=revision.version,
                        **item.model_dump(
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
            now = self.auth.clock()
            self._mark_public_content(workflow, approved, now)
            workflow.status = "published"
            workflow.published_version = revision.version
            workflow.first_published_at = workflow.first_published_at or now
            workflow.published_at = now
            publication.version += 1
            return await self._record(
                principal,
                publication,
                "translation.published",
                language=language,
                approved_version=revision.version,
                **(release_details or {}),
            )

    async def withdraw_translation(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        language: Language,
        data: PublicationAction,
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WITHDRAW):
            publication = await self._publication(publication_id, principal=principal)
            if publication.version != data.expected_version:
                raise EditorialVersionConflict()
            if language == publication.original_language or publication.published_version is None:
                raise EditorialError()
            workflow = await self._workflow(publication_id, language)
            if workflow.published_version is None:
                raise EditorialError()
            withdrawn_version = workflow.published_version
            await self.session.execute(
                delete(LiveMedia).where(
                    LiveMedia.publication_id == publication_id,
                    LiveMedia.language == language,
                )
            )
            await self.session.execute(
                delete(LiveTranslation).where(
                    LiveTranslation.publication_id == publication_id,
                    LiveTranslation.language == language,
                )
            )
            workflow.status = "withdrawn"
            workflow.published_version = None
            workflow.published_at = None
            publication.version += 1
            return await self._record(
                principal,
                publication,
                "translation.withdrawn",
                language=language,
                withdrawn_version=withdrawn_version,
                reason=data.reason,
            )

    async def revisions(
        self, principal: Principal, publication_id: uuid.UUID, limit: int, offset: int
    ) -> list[RevisionResponse]:
        async with self._transaction(principal, P.PUBLICATIONS_READ):
            await self._publication(publication_id, principal=principal)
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
            await self._publication(publication_id, principal=principal)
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
            await self._publication(publication_id, principal=principal)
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

    async def notifications(self, principal: Principal) -> list[EditorialNotification]:
        async with self._transaction(principal, None):
            permissions = await get_permissions(self.session, principal.user_id)
            if not permissions.intersection(
                {
                    P.PUBLICATIONS_READ,
                    P.TRANSLATIONS_READ_ASSIGNED,
                    P.PUBLICATIONS_REVIEW,
                    P.PUBLICATIONS_PUBLISH,
                }
            ):
                raise PermissionDenied()
            assignment_rows = await self.session.execute(
                select(TranslationWorkflow.publication_id, TranslationWorkflow.language).where(
                    TranslationWorkflow.assigned_to == principal.user_id
                )
            )
            assignments = {(row[0], row[1]) for row in assignment_rows}
            rows = await self.session.execute(
                select(PublicationEvent, Publication.created_by)
                .join(Publication, Publication.id == PublicationEvent.publication_id)
                .where(
                    PublicationEvent.action.in_(
                        (
                            "publication.submitted",
                            "publication.approved",
                            "publication.changes_requested",
                            "publication.rejected",
                            "publication.published",
                            "publication.withdrawn",
                            "translation.assigned",
                            "translation.submitted",
                            "translation.approved",
                            "translation.changes_requested",
                            "translation.rejected",
                            "translation.published",
                            "translation.withdrawn",
                            "translation.reopened",
                        )
                    )
                )
                .order_by(PublicationEvent.occurred_at.desc())
                .limit(300)
            )
            notices: list[EditorialNotification] = []
            for event, created_by in rows:
                raw_language = event.details.get("language")
                language = raw_language if raw_language in ("fr", "ht", "en") else None
                own_article = created_by == principal.user_id and P.PUBLICATIONS_READ in permissions
                assigned = (event.publication_id, language) in assignments
                reviewer = (
                    event.action in ("publication.submitted", "translation.submitted")
                    and P.PUBLICATIONS_REVIEW in permissions
                )
                publisher = (
                    event.action in ("publication.approved", "translation.approved")
                    and P.PUBLICATIONS_PUBLISH in permissions
                )
                if not (own_article or assigned or reviewer or publisher):
                    continue
                reason = event.details.get("reason")
                notices.append(
                    EditorialNotification(
                        publication_id=event.publication_id,
                        version=event.version,
                        action=event.action,
                        language=language,
                        occurred_at=event.occurred_at,
                        reason=reason if isinstance(reason, str) else None,
                    )
                )
            withdrawals = await self.session.scalars(
                select(WithdrawalRequest)
                .where(
                    (WithdrawalRequest.requested_by == principal.user_id)
                    | (WithdrawalRequest.status == "pending")
                )
                .order_by(WithdrawalRequest.requested_at.desc())
                .limit(50)
            )
            for request in withdrawals:
                if (
                    request.requested_by != principal.user_id
                    and P.PUBLICATIONS_WITHDRAW not in permissions
                ):
                    continue
                notices.append(
                    EditorialNotification(
                        publication_id=request.publication_id,
                        version=request.decision_public_version or request.public_version,
                        action=f"withdrawal.{request.status}",
                        occurred_at=request.decided_at or request.requested_at,
                        reason=request.decision_reason or request.reason,
                    )
                )
            notices.sort(key=lambda item: item.occurred_at, reverse=True)
            return notices[:50]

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
            publication = await self._publication(publication_id, principal=principal)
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
            publication.signature = previous.signature
            current_slugs = {
                item.language: item.slug for item in await self._translations(publication_id)
            }
            restored_languages = {item.language for item in previous.translations}
            workflows = await self.session.scalars(
                select(TranslationWorkflow).where(
                    TranslationWorkflow.publication_id == publication_id
                )
            )
            for workflow in workflows:
                if workflow.language not in restored_languages:
                    if workflow.first_published_at is not None:
                        raise EditorialError()
                    await self.session.delete(workflow)
                else:
                    restored = next(
                        item for item in previous.translations if item.language == workflow.language
                    )
                    if (
                        workflow.first_published_at is not None
                        and current_slugs[workflow.language] != restored.slug
                    ):
                        raise EditorialError()
                    workflow.status = "draft"
                    workflow.approved_by = None
                    workflow.approved_version = None
                    workflow.submitted_by = None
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
                    body_document=translation.body_document,
                    public_references=translation.public_references,
                    references_document=translation.references_document,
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
            publication = await self._publication(publication_id, principal=principal)
            self._mutable(publication, expected_version)
            translations = await self._translations(publication.id)
            if (
                publication.geography_needs_review
                or publication.category is None
                or not translations
                or any(
                    not item.excerpt.strip()
                    or not item.body.strip()
                    or not item.public_references.strip()
                    for item in translations
                    if item.language == publication.original_language
                )
            ):
                raise EditorialIncompleteDraft()
            publication.status = "submitted"
            publication.submitted_by = principal.user_id
            publication.approved_by = None
            original = await self._workflow(publication_id, publication.original_language)
            original.status = "submitted"
            original.submitted_by = principal.user_id
            original.approved_by = None
            original.approved_version = None
            publication.version += 1
            return await self._record(principal, publication, "publication.submitted")

    async def review(
        self, principal: Principal, publication_id: uuid.UUID, data: PublicationReview
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_REVIEW):
            publication = await self._publication(publication_id, principal=principal)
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
                            "publication.signature_updated",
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
            if data.decision in ("request_changes", "reject") and data.reason is None:
                raise EditorialError()
            publication.status = {
                "approve": "approved",
                "request_changes": "changes_requested",
                "reject": "rejected",
            }[data.decision]
            publication.approved_by = principal.user_id if data.decision == "approve" else None
            workflows = await self.session.scalars(
                select(TranslationWorkflow).where(
                    TranslationWorkflow.publication_id == publication_id
                )
            )
            for workflow in workflows:
                if workflow.language == publication.original_language:
                    workflow.status = publication.status
                    workflow.approved_by = publication.approved_by
                    workflow.approved_version = None
            publication.version += 1
            result = await self._record(
                principal,
                publication,
                "publication." + publication.status,
                reason=data.reason,
                **({"super_admin_override": True} if self_review else {}),
            )
            if data.decision == "approve":
                workflows = await self.session.scalars(
                    select(TranslationWorkflow).where(
                        TranslationWorkflow.publication_id == publication_id,
                        TranslationWorkflow.status == "approved",
                        TranslationWorkflow.language == publication.original_language,
                    )
                )
                for workflow in workflows:
                    workflow.approved_version = result.version
            await self.session.flush()
            return await self._response(publication)

    async def _release_plan(self, publication: Publication) -> PublicationReleasePlan:
        workflows = list(
            await self.session.scalars(
                select(TranslationWorkflow).where(
                    TranslationWorkflow.publication_id == publication.id
                )
            )
        )
        original = next(w for w in workflows if w.language == publication.original_language)
        source_version = original.approved_version or original.published_version
        languages = []
        for workflow in sorted(
            workflows, key=lambda w: (w.language != publication.original_language, w.language)
        ):
            if workflow.status != "approved" or workflow.approved_version is None:
                continue
            if (
                workflow.language == publication.original_language
                and publication.status != "approved"
            ):
                continue
            revision = await self.session.scalar(
                select(PublicationRevision).where(
                    PublicationRevision.publication_id == publication.id,
                    PublicationRevision.version == workflow.approved_version,
                )
            )
            if revision is None:
                raise EditorialError()
            snapshot = PublicationResponse.model_validate(revision.snapshot)
            translation = next(
                (t for t in snapshot.translations if t.language == workflow.language), None
            )
            if translation is None:
                raise EditorialError()
            # A language approval points to the submitted immutable snapshot. Legacy
            # approvals of a whole article are also retained and remain publishable.
            approval = await self.session.scalar(
                select(PublicationEvent)
                .where(
                    PublicationEvent.publication_id == publication.id,
                    PublicationEvent.action == "translation.approved",
                    PublicationEvent.details["language"].astext == workflow.language,
                    PublicationEvent.details["approved_version"].astext == str(revision.version),
                )
                .order_by(PublicationEvent.version.desc())
                .limit(1)
            )
            if approval is None and snapshot.status == "approved":
                approval = await self.session.scalar(
                    select(PublicationEvent).where(
                        PublicationEvent.publication_id == publication.id,
                        PublicationEvent.version == revision.version,
                        PublicationEvent.action == "publication.approved",
                    )
                )
            if approval is None:
                raise EditorialError()
            media_ids = {m.media_id for m in snapshot.media if m.language == workflow.language}
            active = (
                set(
                    await self.session.scalars(
                        select(MediaAsset.id).where(
                            MediaAsset.id.in_(media_ids),
                            MediaAsset.status == "active",
                        )
                    )
                )
                if media_ids
                else set()
            )
            warnings = []
            if not snapshot.signature:
                warnings.append("Signature éditoriale non renseignée dans cette révision.")
            if snapshot.geography_needs_review or not snapshot.category:
                warnings.append("Classement historique incomplet dans cette révision.")
            if not translation.public_references.strip():
                warnings.append("Références publiques non renseignées dans cette révision.")
            if (
                workflow.source_version
                and source_version
                and workflow.source_version != source_version
            ):
                warnings.append(
                    f"Traduction fondée sur l’original v{workflow.source_version} ; "
                    "une version originale approuvée plus récente existe "
                    f"(v{source_version})."
                )
            if media_ids != active:
                warnings.append(
                    "Un média approuvé est indisponible. Remplacez-le puis faites valider "
                    "la modification."
                )
            languages.append(
                ReleaseLanguage(
                    language=workflow.language,
                    approved_version=revision.version,
                    title=translation.title,
                    excerpt=translation.excerpt,
                    signature=snapshot.signature,
                    geographic_scope=snapshot.geographic_scope,
                    category=snapshot.category,
                    topics=snapshot.topics,
                    country_code=snapshot.country_code,
                    department_code=snapshot.department_code,
                    locality=snapshot.locality,
                    public_references=translation.public_references,
                    media_count=len(media_ids),
                    source_version=workflow.source_version,
                    approved_at=approval.occurred_at,
                    can_publish=media_ids == active,
                    warnings=warnings,
                )
            )
        public = await self.session.scalars(
            select(LiveTranslation)
            .where(
                LiveTranslation.publication_id == publication.id,
            )
            .order_by(LiveTranslation.language)
        )
        return PublicationReleasePlan(
            publication_id=publication.id,
            expected_version=publication.version,
            original_language=publication.original_language,
            original_required=publication.published_version is None,
            languages=languages,
            published_languages=[
                ReleasedLanguage(language=t.language, published_version=t.version, title=t.title)
                for t in public
            ],
        )

    async def release_plan(
        self, principal: Principal, publication_id: uuid.UUID
    ) -> PublicationReleasePlan:
        async with self._transaction(principal, P.PUBLICATIONS_PUBLISH):
            publication = await self._publication(publication_id, principal=principal)
            return await self._release_plan(publication)

    async def release(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        data: PublicationPublish,
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_PUBLISH):
            publication = await self._publication(publication_id, principal=principal)
            if publication.version != data.expected_version:
                raise EditorialVersionConflict()
            plan = await self._release_plan(publication)
            selected = {item.language: item.approved_version for item in data.selections}
            candidates = {item.language: item for item in plan.languages}
            if plan.original_required and plan.original_language not in selected:
                raise EditorialError()
            for language, approved_version in selected.items():
                candidate = candidates.get(language)
                if candidate is None or candidate.approved_version != approved_version:
                    raise EditorialVersionConflict()
                if not candidate.can_publish:
                    raise MediaError()
            # Lock and validate every selected asset before any projection is replaced.
            revisions = await self.session.scalars(
                select(PublicationRevision).where(
                    PublicationRevision.publication_id == publication_id,
                    PublicationRevision.version.in_(set(selected.values())),
                )
            )
            media_ids = {
                m.media_id
                for row in revisions
                for m in PublicationResponse.model_validate(row.snapshot).media
                if selected.get(m.language) == row.version
            }
            for media_id in sorted(media_ids):
                await self._active_media(principal, media_id)
            details = {
                "release_batch_id": str(uuid.uuid4()),
                "confirmed": True,
                "selected_versions": {key: selected[key] for key in sorted(selected)},
            }
            result: PublicationResponse | None = None
            if plan.original_language in selected:
                result = await self.publish(
                    principal,
                    publication_id,
                    publication.version,
                    languages={plan.original_language},
                    release_details=details,
                )
            for language in sorted(set(selected) - {plan.original_language}):
                result = await self.publish_translation(
                    principal,
                    publication_id,
                    language,
                    publication.version,
                    release_details=details,
                )
            assert result is not None
            return result

    async def publish(
        self,
        principal: Principal,
        publication_id: uuid.UUID,
        expected_version: int,
        *,
        direct_exception: bool = False,
        languages: set[str] | None = None,
        release_details: dict[str, Any] | None = None,
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_PUBLISH):
            publication = await self._publication(publication_id, principal=principal)
            if publication.version != expected_version:
                raise EditorialVersionConflict()
            if publication.status != "approved" or publication.approved_by is None:
                raise EditorialError()
            original = await self._workflow(publication_id, publication.original_language)
            if original.approved_version is None:
                raise EditorialError()
            revision = await self.session.scalar(
                select(PublicationRevision).where(
                    PublicationRevision.publication_id == publication.id,
                    PublicationRevision.version == original.approved_version,
                )
            )
            if revision is None or revision.snapshot.get("status") != "approved":
                raise EditorialError()
            approved = PublicationResponse.model_validate(revision.snapshot)
            approved_languages = {
                row.language
                for row in await self.session.scalars(
                    select(TranslationWorkflow).where(
                        TranslationWorkflow.publication_id == publication_id,
                        TranslationWorkflow.approved_version == revision.version,
                        TranslationWorkflow.status == "approved",
                    )
                )
            }
            if languages is not None:
                if not languages <= approved_languages:
                    raise EditorialError()
                approved_languages = languages
            if publication.original_language not in approved_languages:
                raise EditorialError()
            for media_id in sorted(
                {media.media_id for media in approved.media if media.language in approved_languages}
            ):
                await self._active_media(principal, media_id)
            await self.session.execute(
                delete(LiveMedia).where(
                    LiveMedia.publication_id == publication.id,
                    LiveMedia.language.in_(approved_languages),
                )
            )
            await self.session.execute(
                delete(LiveTranslation).where(
                    LiveTranslation.publication_id == publication.id,
                    LiveTranslation.language.in_(approved_languages),
                )
            )
            for translation in approved.translations:
                if translation.language not in approved_languages:
                    continue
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
                        body_document=translation.body_document,
                        public_references=translation.public_references,
                        references_document=translation.references_document,
                        signature=approved.signature,
                    )
                    .on_conflict_do_nothing()
                    .returning(LiveTranslation.id)
                )
                if inserted is None:
                    raise EditorialSlugConflict()
            for media in approved.media:
                if media.language not in approved_languages:
                    continue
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
            now = self.auth.clock()
            publication.published_at = now
            publication.first_published_at = publication.first_published_at or now
            publication.version += 1
            workflows = await self.session.scalars(
                select(TranslationWorkflow).where(
                    TranslationWorkflow.publication_id == publication_id,
                    TranslationWorkflow.language.in_(approved_languages),
                )
            )
            for workflow in workflows:
                self._mark_public_content(workflow, approved, now)
                workflow.status = "published"
                workflow.published_version = revision.version
                workflow.first_published_at = workflow.first_published_at or now
                workflow.published_at = now
            publication.status = "published"
            return await self._record(
                principal,
                publication,
                "publication.published",
                approved_version=revision.version,
                **({"direct_exception": True} if direct_exception else {}),
                **(release_details or {}),
            )

    async def direct_publish(
        self, principal: Principal, publication_id: uuid.UUID, data: DirectPublish
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_PUBLISH):
            publication = await self._publication(publication_id, principal=principal)
            if publication.version != data.expected_version:
                raise EditorialVersionConflict()
            if publication.created_by != principal.user_id:
                raise PermissionDenied(P.PUBLICATIONS_PUBLISH)
            if publication.status not in ("draft", "changes_requested"):
                raise EditorialError()
            submitted = await self.submit(principal, publication_id, publication.version)
            approved = await self.review(
                principal,
                publication_id,
                PublicationReview(
                    expected_version=submitted.version,
                    decision="approve",
                    reason=data.reason,
                ),
            )
            return await self.publish(
                principal, publication_id, approved.version, direct_exception=True
            )

    async def reopen(
        self, principal: Principal, publication_id: uuid.UUID, data: PublicationAction
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_REOPEN):
            publication = await self._publication(publication_id, principal=principal)
            if publication.version != data.expected_version:
                raise EditorialVersionConflict()
            if publication.status not in ("approved", "published", "withdrawn", "rejected"):
                raise EditorialError()
            if publication.status == "rejected" and not await has_permission(
                self.session, principal.user_id, P.SUPER_ADMIN_MANAGE
            ):
                raise PermissionDenied(P.SUPER_ADMIN_MANAGE)
            original = await self._workflow(publication_id, publication.original_language)
            original.status = "draft"
            original.approved_by = None
            original.approved_version = None
            original.submitted_by = None
            self._edited(publication)
            publication.version += 1
            return await self._record(
                principal, publication, "publication.reopened", reason=data.reason
            )

    async def withdraw(
        self, principal: Principal, publication_id: uuid.UUID, data: PublicationAction
    ) -> PublicationResponse:
        async with self._transaction(principal, P.PUBLICATIONS_WITHDRAW):
            publication = await self._publication(publication_id, principal=principal)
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
        workflows = await self.session.scalars(
            select(TranslationWorkflow).where(
                TranslationWorkflow.publication_id == publication.id,
            )
        )
        for workflow in workflows:
            workflow.status = "withdrawn"
            workflow.published_version = None
            workflow.published_at = None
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
            publication = await self._publication(publication_id, principal=principal)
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
            publication = await self._publication(publication_id, principal=principal)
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
