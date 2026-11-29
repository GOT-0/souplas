import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta

from sqlalchemy import delete, func, select, update

from souplas.domains.auth.security import decrypt, encrypt
from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.identity.rbac import PermissionCode as P
from souplas.domains.identity.rbac import PermissionDenied, has_permission
from souplas.domains.newsletter.errors import (
    NewsletterError,
    NewsletterNotFound,
    NewsletterVersionConflict,
)
from souplas.domains.newsletter.subscriptions import SubscriptionService
from souplas.models.editorial import LiveTranslation, Publication
from souplas.models.identity import User
from souplas.models.newsletter import (
    NewsletterArticle,
    NewsletterCampaign,
    NewsletterCampaignEvent,
    NewsletterDelivery,
    NewsletterSubscriber,
    NewsletterSubscriberEvent,
)
from souplas.schemas.newsletter import (
    CampaignCancel,
    CampaignContent,
    CampaignResponse,
    CampaignUpdate,
    NewsletterArticleResponse,
    NewsletterEventResponse,
    SubscriberResponse,
)


class NewsletterService:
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

    async def _campaign(self, campaign_id: uuid.UUID) -> NewsletterCampaign:
        row = await self.session.get(NewsletterCampaign, campaign_id, with_for_update=True)
        if row is None:
            raise NewsletterNotFound()
        return row

    @staticmethod
    def _version(campaign: NewsletterCampaign, expected: int) -> None:
        if campaign.version != expected:
            raise NewsletterVersionConflict()

    async def _articles(self, campaign_id: uuid.UUID) -> list[NewsletterArticle]:
        return list(
            await self.session.scalars(
                select(NewsletterArticle)
                .where(NewsletterArticle.campaign_id == campaign_id)
                .order_by(NewsletterArticle.position)
            )
        )

    async def _response(self, campaign: NewsletterCampaign) -> CampaignResponse:
        await self.session.flush()
        response = CampaignResponse.model_validate(campaign)
        response.articles = [
            NewsletterArticleResponse.model_validate(a) for a in await self._articles(campaign.id)
        ]
        counts = await self.session.execute(
            select(NewsletterDelivery.status, func.count())
            .where(NewsletterDelivery.campaign_id == campaign.id)
            .group_by(NewsletterDelivery.status)
        )
        response.deliveries = {str(status): int(count) for status, count in counts}
        return response

    async def _record(
        self,
        principal: Principal,
        campaign: NewsletterCampaign,
        action: str,
        reason: str | None = None,
        super_admin_override: bool = False,
    ) -> CampaignResponse:
        response = await self._response(campaign)
        details: dict[str, object] = {
            "snapshot": response.model_dump(mode="json"),
            "reason": reason,
        }
        if super_admin_override:
            details["super_admin_override"] = True
        self.session.add(
            NewsletterCampaignEvent(
                campaign_id=campaign.id,
                actor_id=principal.user_id,
                version=campaign.version,
                action=action,
                occurred_at=self.auth.clock(),
                details=details,
            )
        )
        await self.session.flush()
        return response

    async def _live(
        self, identifiers: list[uuid.UUID], language: str
    ) -> dict[uuid.UUID, LiveTranslation]:
        await self.session.scalars(
            select(Publication.id)
            .where(Publication.id.in_(identifiers))
            .order_by(Publication.id)
            .with_for_update()
        )
        rows = list(
            await self.session.scalars(
                select(LiveTranslation)
                .join(Publication, Publication.id == LiveTranslation.publication_id)
                .where(
                    LiveTranslation.publication_id.in_(identifiers),
                    LiveTranslation.language == language,
                    Publication.published_at.is_not(None),
                    LiveTranslation.version == Publication.published_version,
                )
            )
        )
        if len(rows) != len(identifiers):
            raise NewsletterError()
        return {row.publication_id: row for row in rows}

    async def _content(self, campaign: NewsletterCampaign, data: CampaignContent) -> None:
        live = await self._live(data.publication_ids, data.language)
        await self.session.execute(
            delete(NewsletterArticle).where(NewsletterArticle.campaign_id == campaign.id)
        )
        for position, identifier in enumerate(data.publication_ids):
            row = live[identifier]
            self.session.add(
                NewsletterArticle(
                    campaign_id=campaign.id,
                    publication_id=identifier,
                    source_revision=row.version,
                    position=position,
                    slug=row.slug,
                    title=row.title,
                    excerpt=row.excerpt,
                )
            )

    async def create(self, principal: Principal, data: CampaignContent) -> CampaignResponse:
        async with self._transaction(principal, P.NEWSLETTER_WRITE):
            campaign = NewsletterCampaign(
                created_by=principal.user_id, **data.model_dump(exclude={"publication_ids"})
            )
            self.session.add(campaign)
            await self.session.flush()
            await self._content(campaign, data)
            return await self._record(principal, campaign, "campaign.created")

    async def update(
        self, principal: Principal, campaign_id: uuid.UUID, data: CampaignUpdate
    ) -> CampaignResponse:
        async with self._transaction(principal, P.NEWSLETTER_WRITE):
            campaign = await self._campaign(campaign_id)
            self._version(campaign, data.expected_version)
            if campaign.status != "draft":
                raise NewsletterError()
            campaign.language, campaign.subject, campaign.introduction = (
                data.language,
                data.subject,
                data.introduction,
            )
            campaign.version += 1
            await self.session.flush()
            await self._content(campaign, data)
            return await self._record(principal, campaign, "campaign.updated")

    async def get(self, principal: Principal, campaign_id: uuid.UUID) -> CampaignResponse:
        async with self._transaction(principal, P.NEWSLETTER_READ):
            return await self._response(await self._campaign(campaign_id))

    async def list_campaigns(
        self, principal: Principal, limit: int, offset: int
    ) -> list[CampaignResponse]:
        async with self._transaction(principal, P.NEWSLETTER_READ):
            rows = list(
                await self.session.scalars(
                    select(NewsletterCampaign)
                    .order_by(NewsletterCampaign.created_at.desc(), NewsletterCampaign.id)
                    .limit(limit)
                    .offset(offset)
                )
            )
            return [await self._response(row) for row in rows]

    async def queue(
        self, principal: Principal, campaign_id: uuid.UUID, expected: int
    ) -> CampaignResponse:
        async with self._transaction(principal, P.NEWSLETTER_SEND):
            campaign = await self._campaign(campaign_id)
            self._version(campaign, expected)
            if campaign.status != "draft":
                raise NewsletterError()
            contributor = await self.session.scalar(
                select(NewsletterCampaignEvent.id)
                .where(
                    NewsletterCampaignEvent.campaign_id == campaign_id,
                    NewsletterCampaignEvent.actor_id == principal.user_id,
                    NewsletterCampaignEvent.action.in_(("campaign.created", "campaign.updated")),
                )
                .limit(1)
            )
            self_review = contributor is not None
            if self_review and not await has_permission(
                self.session, principal.user_id, P.SUPER_ADMIN_MANAGE
            ):
                raise PermissionDenied()
            articles = await self._articles(campaign_id)
            live = await self._live([a.publication_id for a in articles], campaign.language)
            if not articles or any(
                live[a.publication_id].version != a.source_revision for a in articles
            ):
                raise NewsletterVersionConflict()
            recipients = list(
                await self.session.scalars(
                    select(NewsletterSubscriber)
                    .where(
                        NewsletterSubscriber.status == "active",
                        NewsletterSubscriber.language == campaign.language,
                    )
                    .order_by(NewsletterSubscriber.id)
                    .limit(self.auth.settings.newsletter_max_recipients + 1)
                    .with_for_update()
                )
            )
            if not recipients or len(recipients) > self.auth.settings.newsletter_max_recipients:
                raise NewsletterError()
            now = self.auth.clock()
            base = str(self.auth.settings.newsletter_public_base_url).rstrip("/")
            parts = [campaign.introduction]
            for article in articles:
                parts.append(
                    f"{article.title}\n{article.excerpt}\n"
                    f"{base}{self.auth.settings.api_v1_prefix}/publications/{campaign.language}/{article.slug}"
                )
            instruction = {"fr": "Se désabonner", "ht": "Dezabòne", "en": "Unsubscribe"}[
                campaign.language
            ]
            for subscriber in recipients:
                if subscriber.unsubscribe_ciphertext is None:
                    raise NewsletterError()
                token = decrypt(self.auth.settings, subscriber.unsubscribe_ciphertext)
                url = SubscriptionService(self.auth).action_url("unsubscribe", token)
                payload = json.dumps(
                    {
                        "recipient": subscriber.email,
                        "subject": campaign.subject,
                        "body": "\n\n".join(parts) + f"\n\n{instruction}\n{url}\n",
                    }
                )
                self.session.add(
                    NewsletterDelivery(
                        subscriber_id=subscriber.id,
                        campaign_id=campaign.id,
                        kind="campaign",
                        generation=subscriber.generation,
                        payload_ciphertext=encrypt(self.auth.settings, payload),
                        next_attempt_at=now,
                        expires_at=now + timedelta(days=7),
                    )
                )
            campaign.status, campaign.queued_by, campaign.queued_at = (
                "queued",
                principal.user_id,
                now,
            )
            campaign.recipient_count, campaign.version = len(recipients), campaign.version + 1
            return await self._record(
                principal,
                campaign,
                "campaign.queued",
                super_admin_override=self_review,
            )

    async def cancel(
        self, principal: Principal, campaign_id: uuid.UUID, data: CampaignCancel
    ) -> CampaignResponse:
        async with self._transaction(principal, P.NEWSLETTER_SEND):
            campaign = await self._campaign(campaign_id)
            self._version(campaign, data.expected_version)
            if campaign.status == "cancelled":
                raise NewsletterError()
            campaign.status, campaign.version = "cancelled", campaign.version + 1
            await self.session.execute(
                update(NewsletterDelivery)
                .where(
                    NewsletterDelivery.campaign_id == campaign_id,
                    NewsletterDelivery.status == "pending",
                )
                .values(
                    status="discarded",
                    payload_ciphertext=None,
                    lease_id=None,
                    locked_until=None,
                    last_error="campaign_cancelled",
                )
            )
            return await self._record(principal, campaign, "campaign.cancelled", data.reason)

    async def events(
        self, principal: Principal, campaign_id: uuid.UUID, limit: int, offset: int
    ) -> list[NewsletterEventResponse]:
        async with self._transaction(principal, P.NEWSLETTER_READ):
            await self._campaign(campaign_id)
            rows = await self.session.scalars(
                select(NewsletterCampaignEvent)
                .where(NewsletterCampaignEvent.campaign_id == campaign_id)
                .order_by(NewsletterCampaignEvent.version)
                .limit(limit)
                .offset(offset)
            )
            return [NewsletterEventResponse.model_validate(row) for row in rows]

    async def subscribers(
        self,
        principal: Principal,
        status: str | None,
        language: str | None,
        limit: int,
        offset: int,
    ) -> list[SubscriberResponse]:
        async with self._transaction(principal, P.NEWSLETTER_SUBSCRIBERS_READ):
            query = select(NewsletterSubscriber)
            if status is not None:
                query = query.where(NewsletterSubscriber.status == status)
            if language is not None:
                query = query.where(NewsletterSubscriber.language == language)
            rows = await self.session.scalars(
                query.order_by(NewsletterSubscriber.created_at, NewsletterSubscriber.id)
                .limit(limit)
                .offset(offset)
            )
            return [SubscriberResponse.model_validate(row) for row in rows]

    async def subscription_events(
        self, principal: Principal, subscriber_id: uuid.UUID, limit: int, offset: int
    ) -> list[NewsletterEventResponse]:
        async with self._transaction(principal, P.NEWSLETTER_SUBSCRIBERS_READ):
            if await self.session.get(NewsletterSubscriber, subscriber_id) is None:
                raise NewsletterNotFound()
            rows = await self.session.scalars(
                select(NewsletterSubscriberEvent)
                .where(NewsletterSubscriberEvent.subscriber_id == subscriber_id)
                .order_by(NewsletterSubscriberEvent.version)
                .limit(limit)
                .offset(offset)
            )
            return [NewsletterEventResponse.model_validate(row) for row in rows]
