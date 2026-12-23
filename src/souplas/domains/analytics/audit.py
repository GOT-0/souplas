import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Integer, cast, func, literal, select, union_all
from sqlalchemy.dialects.postgresql import UUID

from souplas.domains.advertising.service import AdvertisingService
from souplas.domains.analytics.errors import AnalyticsError
from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.identity.rbac import PermissionCode as P
from souplas.models import (
    AdvertisementEvent,
    AuthEvent,
    CommentEvent,
    ContactEvent,
    MediaEvent,
    NewsletterCampaignEvent,
    NewsletterSubscriberEvent,
    PublicationEvent,
    ReportEvent,
    ReportingEvent,
    UserRole,
)
from souplas.models.editorial import HomepageSelectionEvent, WithdrawalRequest
from souplas.schemas.analytics import AuditResponse


class AuditService:
    def __init__(self, auth: AuthService) -> None:
        self.auth, self.session = auth, auth.session

    async def events(
        self,
        principal: Principal,
        domain: str | None,
        entity_id: uuid.UUID | None,
        actor_id: uuid.UUID | None,
        start: datetime | None,
        end: datetime | None,
        limit: int,
        offset: int,
    ) -> list[AuditResponse]:
        async with AdvertisingService(self.auth)._transaction(principal, P.AUDIT_READ):
            end = end or self.auth.clock()
            start = start or end - timedelta(days=7)
            if start > end or end - start > timedelta(days=31):
                raise AnalyticsError()
            sources: list[Any] = []
            for model, name, kind, entity, actor, version in (
                (
                    ContactEvent,
                    "contact",
                    "contact_message",
                    ContactEvent.message_id,
                    ContactEvent.actor_id,
                    ContactEvent.version,
                ),
                (
                    AuthEvent,
                    "auth",
                    "user",
                    func.coalesce(
                        cast(AuthEvent.details["target_user_id"].astext, UUID(as_uuid=True)),
                        AuthEvent.user_id,
                    ),
                    AuthEvent.user_id,
                    literal(None, Integer()),
                ),
                (
                    ReportingEvent,
                    "reporting",
                    "proposal",
                    ReportingEvent.proposal_id,
                    ReportingEvent.actor_id,
                    literal(None, Integer()),
                ),
                (
                    PublicationEvent,
                    "editorial",
                    "publication",
                    PublicationEvent.publication_id,
                    PublicationEvent.actor_id,
                    PublicationEvent.version,
                ),
                (
                    MediaEvent,
                    "media",
                    "media",
                    MediaEvent.media_id,
                    MediaEvent.actor_id,
                    MediaEvent.version,
                ),
                (
                    CommentEvent,
                    "community",
                    "comment",
                    CommentEvent.comment_id,
                    CommentEvent.actor_id,
                    CommentEvent.version,
                ),
                (
                    ReportEvent,
                    "community",
                    "comment_report",
                    ReportEvent.report_id,
                    ReportEvent.actor_id,
                    ReportEvent.version,
                ),
                (
                    NewsletterCampaignEvent,
                    "newsletter",
                    "campaign",
                    NewsletterCampaignEvent.campaign_id,
                    NewsletterCampaignEvent.actor_id,
                    NewsletterCampaignEvent.version,
                ),
                (
                    NewsletterSubscriberEvent,
                    "newsletter",
                    "subscriber",
                    NewsletterSubscriberEvent.subscriber_id,
                    literal(None, UUID()),
                    NewsletterSubscriberEvent.version,
                ),
                (
                    AdvertisementEvent,
                    "advertising",
                    "advertisement",
                    AdvertisementEvent.advertisement_id,
                    AdvertisementEvent.actor_id,
                    AdvertisementEvent.version,
                ),
            ):
                sources.append(
                    select(
                        model.id.label("event_id"),
                        literal(name).label("domain"),
                        literal(kind).label("entity_type"),
                        entity.label("entity_id"),
                        actor.label("actor_id"),
                        model.action.label("action"),
                        version.label("version"),
                        model.occurred_at.label("occurred_at"),
                    ).where(model.occurred_at.between(start, end))
                )
            for role_action, role_actor, occurred in (
                ("role.assigned", UserRole.assigned_by, UserRole.assigned_at),
                ("role.revoked", UserRole.revoked_by, UserRole.revoked_at),
            ):
                sources.append(
                    select(
                        UserRole.id.label("event_id"),
                        literal("identity").label("domain"),
                        literal("role_assignment").label("entity_type"),
                        UserRole.id.label("entity_id"),
                        role_actor.label("actor_id"),
                        literal(role_action).label("action"),
                        literal(None, Integer()).label("version"),
                        occurred.label("occurred_at"),
                    ).where(occurred.between(start, end))
                )
            request = WithdrawalRequest
            sources.append(
                select(
                    HomepageSelectionEvent.id.label("event_id"),
                    literal("editorial").label("domain"),
                    literal("homepage").label("entity_type"),
                    literal(None, UUID()).label("entity_id"),
                    HomepageSelectionEvent.actor_id.label("actor_id"),
                    literal("homepage.selection.updated").label("action"),
                    HomepageSelectionEvent.version.label("version"),
                    HomepageSelectionEvent.occurred_at.label("occurred_at"),
                ).where(HomepageSelectionEvent.occurred_at.between(start, end))
            )
            for action, actor, occurred, revision in (
                (
                    literal("withdrawal.requested"),
                    request.requested_by,
                    request.requested_at,
                    request.public_version,
                ),
                (
                    literal("withdrawal.") + request.status,
                    request.decided_by,
                    request.decided_at,
                    request.decision_public_version,
                ),
            ):
                sources.append(
                    select(
                        request.id.label("event_id"),
                        literal("editorial").label("domain"),
                        literal("publication").label("entity_type"),
                        request.publication_id.label("entity_id"),
                        actor.label("actor_id"),
                        action.label("action"),
                        revision.label("version"),
                        occurred.label("occurred_at"),
                    ).where(occurred.between(start, end))
                )
            events = union_all(*sources).subquery()
            query = select(events)
            for value, column in (
                (domain, events.c.domain),
                (entity_id, events.c.entity_id),
                (actor_id, events.c.actor_id),
            ):
                if value is not None:
                    query = query.where(column == value)
            rows = await self.session.execute(
                query.order_by(
                    events.c.occurred_at.desc(), events.c.domain, events.c.event_id, events.c.action
                )
                .limit(limit)
                .offset(offset)
            )
            return [AuditResponse.model_validate(dict(row._mapping)) for row in rows]
