import asyncio
import json
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import cast

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from souplas.core.config import Settings, get_settings
from souplas.db.session import AsyncSessionFactory
from souplas.domains.auth.mail import deliver_smtp
from souplas.domains.auth.security import decrypt, utcnow
from souplas.models.editorial import LiveTranslation, Publication
from souplas.models.newsletter import (
    NewsletterArticle,
    NewsletterCampaign,
    NewsletterConfirmation,
    NewsletterDelivery,
    NewsletterSubscriber,
)

Claim = tuple[uuid.UUID, uuid.UUID, str]


def discard(delivery: NewsletterDelivery, reason: str) -> None:
    delivery.status, delivery.payload_ciphertext, delivery.last_error = "discarded", None, reason
    delivery.lease_id, delivery.locked_until = None, None


async def _claim(
    factory: async_sessionmaker[AsyncSession],
    now: datetime,
    visited: set[uuid.UUID],
    max_attempts: int = 5,
) -> tuple[bool, Claim | None]:
    async with factory() as session, session.begin():
        candidate = (
            await session.execute(
                select(
                    NewsletterDelivery.id,
                    NewsletterDelivery.campaign_id,
                    NewsletterDelivery.subscriber_id,
                )
                .where(
                    NewsletterDelivery.status == "pending",
                    NewsletterDelivery.next_attempt_at <= now,
                    or_(
                        NewsletterDelivery.locked_until.is_(None),
                        NewsletterDelivery.locked_until <= now,
                    ),
                    NewsletterDelivery.id.not_in(visited),
                )
                .order_by(NewsletterDelivery.created_at, NewsletterDelivery.id)
                .limit(1)
            )
        ).first()
        if candidate is None:
            return False, None
        identifier, campaign_id, subscriber_id = candidate
        visited.add(identifier)
        reason = None
        # Same order as management: campaign -> publications -> subscriber -> delivery.
        if campaign_id is not None:
            campaign = await session.get(
                NewsletterCampaign, campaign_id, with_for_update={"skip_locked": True}
            )
            if campaign is None:
                return True, None
            articles = list(
                await session.scalars(
                    select(NewsletterArticle).where(NewsletterArticle.campaign_id == campaign_id)
                )
            )
            ids = [article.publication_id for article in articles]
            locked = list(
                await session.scalars(
                    select(Publication.id)
                    .where(Publication.id.in_(ids))
                    .order_by(Publication.id)
                    .with_for_update(skip_locked=True)
                )
            )
            if len(locked) != len(ids):
                return True, None
            live = dict(
                (
                    await session.execute(
                        select(LiveTranslation.publication_id, LiveTranslation.version)
                        .join(Publication, Publication.id == LiveTranslation.publication_id)
                        .where(
                            LiveTranslation.publication_id.in_(ids),
                            LiveTranslation.language == campaign.language,
                            Publication.published_at.is_not(None),
                            LiveTranslation.version == Publication.published_version,
                        )
                    )
                ).all()
            )
            if campaign.status != "queued":
                reason = "campaign_cancelled"
            elif not articles or any(
                live.get(a.publication_id) != a.source_revision for a in articles
            ):
                reason = "article_unavailable"
        subscriber = await session.get(
            NewsletterSubscriber, subscriber_id, with_for_update={"skip_locked": True}
        )
        if subscriber is None:
            return True, None
        delivery = await session.get(
            NewsletterDelivery, identifier, with_for_update={"skip_locked": True}
        )
        if (
            delivery is None
            or delivery.status != "pending"
            or delivery.next_attempt_at > now
            or (delivery.locked_until is not None and delivery.locked_until > now)
        ):
            return True, None
        if delivery.expires_at <= now:
            reason = "expired"
        elif delivery.generation != subscriber.generation:
            reason = "subscription_changed"
        elif delivery.kind == "confirmation":
            confirmation = await session.get(NewsletterConfirmation, delivery.confirmation_id)
            if (
                subscriber.status != "pending"
                or confirmation is None
                or confirmation.used_at is not None
                or confirmation.expires_at <= now
            ):
                reason = "confirmation_obsolete"
        elif subscriber.status != "active":
            reason = "not_subscribed"
        if reason is not None:
            discard(delivery, reason)
            return True, None
        if delivery.attempts >= max_attempts:
            delivery.status, delivery.payload_ciphertext = "failed", None
            delivery.lease_id, delivery.locked_until = None, None
            delivery.last_error = "attempt_limit"
            return True, None
        if delivery.payload_ciphertext is None:
            discard(delivery, "missing_payload")
            return True, None
        lease = uuid.uuid4()
        delivery.lease_id, delivery.locked_until = lease, now + timedelta(minutes=2)
        delivery.attempts += 1
        return True, (delivery.id, lease, delivery.payload_ciphertext)


async def send_newsletter_mail(
    settings: Settings | None = None,
    factory: async_sessionmaker[AsyncSession] | None = None,
    limit: int = 20,
    clock: Callable[[], datetime] = utcnow,
) -> int:
    settings, factory = settings or get_settings(), factory or AsyncSessionFactory
    if not settings.smtp_host or not settings.smtp_from:
        return 0
    sent, visited = 0, set[uuid.UUID]()
    for _ in range(limit):
        available, claim = await _claim(factory, clock(), visited, settings.mail_max_attempts)
        if not available:
            break
        if claim is None:
            continue
        identifier, lease, ciphertext = claim
        # Recheck a cancellation committed between claim and SMTP. No network I/O under locks.
        async with factory() as session, session.begin():
            ready = await session.scalar(
                select(NewsletterDelivery.id).where(
                    NewsletterDelivery.id == identifier,
                    NewsletterDelivery.status == "pending",
                    NewsletterDelivery.lease_id == lease,
                )
            )
        if ready is None:
            continue
        error = None
        try:
            payload = cast(dict[str, str], json.loads(decrypt(settings, ciphertext)))
            domain = str(settings.smtp_from).rsplit("@", 1)[-1]
            payload["message_id"] = f"<{identifier}@{domain}>"
            await asyncio.to_thread(deliver_smtp, settings, payload)
        except Exception as exc:
            error = type(exc).__name__[:100]
        async with factory() as session, session.begin():
            delivery = await session.get(NewsletterDelivery, identifier, with_for_update=True)
            if delivery is None or delivery.status != "pending" or delivery.lease_id != lease:
                continue
            delivery.lease_id, delivery.locked_until = None, None
            if error is None:
                delivery.status, delivery.delivered_at, delivery.payload_ciphertext = (
                    "sent",
                    clock(),
                    None,
                )
                delivery.last_error = None
                sent += 1
            elif delivery.attempts >= settings.mail_max_attempts:
                delivery.status, delivery.payload_ciphertext, delivery.last_error = (
                    "failed",
                    None,
                    error,
                )
            else:
                delivery.last_error = error
                delivery.next_attempt_at = clock() + timedelta(
                    seconds=settings.mail_retry_seconds * 2 ** (delivery.attempts - 1)
                )
    return sent
