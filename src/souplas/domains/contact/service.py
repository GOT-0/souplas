import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy import BigInteger, func, literal, select
from sqlalchemy.dialects.postgresql import insert

from souplas.domains.auth.security import decrypt, encrypt
from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.contact.errors import ContactError, ContactNotFound
from souplas.domains.identity.rbac import PermissionCode as P
from souplas.models.contact import ContactEvent, ContactMessage
from souplas.models.editorial import LiveTranslation, Publication
from souplas.models.identity import User
from souplas.schemas.contact import (
    ContactDetail,
    ContactEventResponse,
    ContactPage,
    ContactReceipt,
    ContactSubmission,
    ContactSummary,
    ContactTransition,
)


class ContactService:
    def __init__(self, auth: AuthService) -> None:
        self.auth, self.session = auth, auth.session

    @asynccontextmanager
    async def _transaction(self, principal: Principal, permission: str) -> AsyncIterator[None]:
        async with (
            self.session.begin_nested() if self.session.in_transaction() else self.session.begin()
        ):
            await self.session.scalar(
                select(User.id).where(User.id == principal.user_id).with_for_update()
            )
            await self.auth.authorize(principal, permission)
            yield

    def _payload(self, row: ContactMessage) -> dict[str, Any]:
        return dict(json.loads(decrypt(self.auth.settings, row.payload_ciphertext)))

    def _summary(self, row: ContactMessage) -> ContactSummary:
        payload = self._payload(row)
        return ContactSummary(
            **{
                key: getattr(row, key)
                for key in (
                    "id",
                    "language",
                    "publication_id",
                    "status",
                    "version",
                    "created_at",
                    "processed_at",
                    "processed_by",
                )
            },
            **{
                key: payload.get(key)
                for key in (
                    "name",
                    "subject",
                    "article_title",
                    "article_slug",
                    "article_version",
                )
            },
        )

    async def submit(self, data: ContactSubmission, address: str) -> ContactReceipt:
        # The existing limiter stores only hashed keys, never the IP or email.
        await self.auth.rate_limit(f"contact-ip:{address}", 5, 3600)
        await self.auth.rate_limit(f"contact-email:{str(data.email).casefold()}", 3, 3600)
        async with self.session.begin():
            # Serialize retries of the same public request without exposing its contents.
            await self.session.execute(
                select(
                    func.pg_advisory_xact_lock(
                        literal(data.request_id.int % (2**63 - 1), BigInteger)
                    )
                )
            )
            existing = await self.session.get(ContactMessage, data.request_id)
            request = data.model_dump(mode="json", exclude={"request_id", "website"})
            if existing is not None:
                previous = self._payload(existing)
                if any(previous.get(key) != value for key, value in request.items()):
                    raise ContactError()
                return ContactReceipt(reference=existing.id)
            payload = {
                **request,
                "article_title": None,
                "article_slug": None,
                "article_version": None,
            }
            if data.publication_id is not None:
                publication = await self.session.scalar(
                    select(Publication)
                    .where(Publication.id == data.publication_id)
                    .with_for_update()
                )
                live = await self.session.scalar(
                    select(LiveTranslation).where(
                        LiveTranslation.publication_id == data.publication_id,
                        LiveTranslation.language == data.language,
                    )
                )
                if publication is None or publication.published_at is None or live is None:
                    raise ContactNotFound()
                payload.update(
                    article_title=live.title, article_slug=live.slug, article_version=live.version
                )
            now = self.auth.clock()
            await self.session.execute(
                insert(ContactMessage).values(
                    id=data.request_id,
                    language=data.language,
                    publication_id=data.publication_id,
                    payload_ciphertext=encrypt(
                        self.auth.settings, json.dumps(payload, ensure_ascii=False)
                    ),
                    status="new",
                    version=1,
                    created_at=now,
                )
            )
            self.session.add(
                ContactEvent(
                    message_id=data.request_id,
                    actor_id=None,
                    version=1,
                    action="contact.received",
                    occurred_at=now,
                )
            )
            await self.session.flush()
            return ContactReceipt(reference=data.request_id)

    async def list(
        self,
        principal: Principal,
        status: str | None,
        limit: int,
        offset: int,
    ) -> ContactPage:
        async with self._transaction(principal, P.CONTACT_READ):
            query = select(ContactMessage)
            if status is not None:
                query = query.where(ContactMessage.status == status)
            total = await self.session.scalar(select(func.count()).select_from(query.subquery()))
            rows = await self.session.scalars(
                query.order_by(
                    ContactMessage.created_at.desc(),
                    ContactMessage.id.desc(),
                )
                .limit(limit)
                .offset(offset)
            )
            return ContactPage(
                items=[self._summary(row) for row in rows],
                total=total or 0,
                limit=limit,
                offset=offset,
            )

    async def _detail(self, row: ContactMessage) -> ContactDetail:
        payload = self._payload(row)
        events = await self.session.scalars(
            select(ContactEvent)
            .where(
                ContactEvent.message_id == row.id,
            )
            .order_by(ContactEvent.version)
        )
        return ContactDetail(
            **self._summary(row).model_dump(),
            email=payload["email"],
            message=payload["message"],
            events=[ContactEventResponse.model_validate(event) for event in events],
        )

    async def get(self, principal: Principal, identifier: uuid.UUID) -> ContactDetail:
        async with self._transaction(principal, P.CONTACT_READ):
            row = await self.session.get(ContactMessage, identifier)
            if row is None:
                raise ContactNotFound()
            return await self._detail(row)

    async def transition(
        self,
        principal: Principal,
        identifier: uuid.UUID,
        data: ContactTransition,
    ) -> ContactDetail:
        async with self._transaction(principal, P.CONTACT_MANAGE):
            await self.auth.authorize(principal, P.CONTACT_READ)
            row = await self.session.scalar(
                select(ContactMessage)
                .where(
                    ContactMessage.id == identifier,
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if row is None:
                raise ContactNotFound()
            if row.version != data.expected_version:
                raise ContactError()
            if row.status == data.status:
                return await self._detail(row)
            now = self.auth.clock()
            row.status, row.version = data.status, row.version + 1
            row.processed_at = now if data.status == "processed" else None
            row.processed_by = principal.user_id if data.status == "processed" else None
            self.session.add(
                ContactEvent(
                    message_id=row.id,
                    actor_id=principal.user_id,
                    version=row.version,
                    action="contact.processed"
                    if data.status == "processed"
                    else "contact.reopened",
                    occurred_at=now,
                )
            )
            await self.session.flush()
            return await self._detail(row)
