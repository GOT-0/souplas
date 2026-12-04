import json
import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from souplas.domains.auth.errors import RateLimited
from souplas.domains.auth.security import encrypt, new_token, token_hash
from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.newsletter.errors import NewsletterInvalidToken
from souplas.models.newsletter import (
    NewsletterConfirmation,
    NewsletterDelivery,
    NewsletterSubscriber,
    NewsletterSubscriberEvent,
)


class SubscriptionService:
    def __init__(self, auth: AuthService) -> None:
        self.auth, self.session = auth, auth.session

    def action_url(self, action: str, token: str) -> str:
        base = str(self.auth.settings.newsletter_public_base_url).rstrip("/")
        return f"{base}{self.auth.settings.api_v1_prefix}/newsletter/{action}#{token}"

    async def _event(self, subscriber: NewsletterSubscriber, action: str) -> None:
        await self.session.flush()
        self.session.add(
            NewsletterSubscriberEvent(
                subscriber_id=subscriber.id,
                version=subscriber.version,
                action=action,
                occurred_at=self.auth.clock(),
                details={
                    "language": subscriber.language,
                    "status": subscriber.status,
                    "generation": subscriber.generation,
                },
            )
        )
        await self.session.flush()

    async def _discard(self, subscriber_id: uuid.UUID) -> None:
        await self.session.execute(
            update(NewsletterDelivery)
            .where(
                NewsletterDelivery.subscriber_id == subscriber_id,
                NewsletterDelivery.status == "pending",
            )
            .values(
                status="discarded",
                payload_ciphertext=None,
                lease_id=None,
                locked_until=None,
                last_error="subscription_changed",
            )
        )

    def _mail(
        self,
        subscriber: NewsletterSubscriber,
        kind: str,
        subject: str,
        body: str,
        confirmation: NewsletterConfirmation | None = None,
    ) -> None:
        now = self.auth.clock()
        payload = json.dumps({"recipient": subscriber.email, "subject": subject, "body": body})
        self.session.add(
            NewsletterDelivery(
                subscriber_id=subscriber.id,
                generation=subscriber.generation,
                kind=kind,
                confirmation_id=confirmation.id if confirmation else None,
                payload_ciphertext=encrypt(self.auth.settings, payload),
                next_attempt_at=now,
                expires_at=confirmation.expires_at if confirmation else now + timedelta(days=7),
                created_at=now,
            )
        )

    async def subscribe(self, email: str, language: str) -> None:
        email = email.strip().casefold()
        # Commit address throttling separately; repeated requests remain indistinguishable.
        try:
            await self.auth.rate_limit(f"newsletter-address:{email}", 3, 3600)
        except RateLimited:
            return
        async with self.session.begin():
            now = self.auth.clock()
            inserted = await self.session.scalar(
                insert(NewsletterSubscriber)
                .values(email=email, language=language, requested_at=now)
                .on_conflict_do_nothing(index_elements=[NewsletterSubscriber.email])
                .returning(NewsletterSubscriber.id)
            )
            subscriber = await self.session.scalar(
                select(NewsletterSubscriber)
                .where(NewsletterSubscriber.email == email)
                .with_for_update()
            )
            if subscriber is None:
                raise NewsletterInvalidToken()
            if subscriber.status == "active":
                return
            if inserted is None:
                subscriber.version += 1
            subscriber.status, subscriber.language, subscriber.requested_at = (
                "pending",
                language,
                now,
            )
            subscriber.confirmed_at = None
            await self.session.execute(
                update(NewsletterConfirmation)
                .where(
                    NewsletterConfirmation.subscriber_id == subscriber.id,
                    NewsletterConfirmation.used_at.is_(None),
                )
                .values(used_at=now)
            )
            await self._discard(subscriber.id)
            token = new_token()
            confirmation = NewsletterConfirmation(
                subscriber_id=subscriber.id,
                token_hash=token_hash(token),
                created_at=now,
                expires_at=now + timedelta(hours=self.auth.settings.newsletter_confirmation_hours),
            )
            self.session.add(confirmation)
            await self.session.flush()
            subject, instruction = {
                "fr": ("Confirmez votre abonnement SouPlas", "Confirmer mon abonnement"),
                "ht": ("Konfime abònman SouPlas ou", "Konfime abònman mwen"),
                "en": ("Confirm your SouPlas subscription", "Confirm my subscription"),
            }[language]
            self._mail(
                subscriber,
                "confirmation",
                subject,
                f"{instruction}\n{self.action_url('confirm', token)}\n",
                confirmation,
            )
            await self._event(subscriber, "subscription.requested")

    async def confirm(self, token: str) -> None:
        async with self.session.begin():
            confirmation = await self.session.scalar(
                select(NewsletterConfirmation).where(
                    NewsletterConfirmation.token_hash == token_hash(token)
                )
            )
            if confirmation is None:
                raise NewsletterInvalidToken()
            subscriber = await self.session.get(
                NewsletterSubscriber,
                confirmation.subscriber_id,
                with_for_update=True,
                populate_existing=True,
            )
            await self.session.refresh(confirmation)
            now = self.auth.clock()
            if (
                subscriber is None
                or subscriber.status != "pending"
                or confirmation.used_at is not None
                or confirmation.expires_at <= now
            ):
                raise NewsletterInvalidToken()
            confirmation.used_at = now
            subscriber.status, subscriber.confirmed_at, subscriber.unsubscribed_at = (
                "active",
                now,
                None,
            )
            subscriber.version += 1
            subscriber.generation += 1
            unsubscribe = new_token()
            subscriber.unsubscribe_hash = token_hash(unsubscribe)
            subscriber.unsubscribe_ciphertext = encrypt(self.auth.settings, unsubscribe)
            await self._discard(subscriber.id)
            subject, instruction = {
                "fr": ("Bienvenue à la newsletter SouPlas", "Se désabonner"),
                "ht": ("Byenveni nan bilten SouPlas la", "Dezabòne"),
                "en": ("Welcome to the SouPlas newsletter", "Unsubscribe"),
            }[subscriber.language]
            self._mail(
                subscriber,
                "welcome",
                subject,
                f"{subject}\n\n{instruction}\n{self.action_url('unsubscribe', unsubscribe)}\n",
            )
            await self._event(subscriber, "subscription.confirmed")

    async def unsubscribe(self, token: str) -> None:
        async with self.session.begin():
            subscriber = await self.session.scalar(
                select(NewsletterSubscriber)
                .where(NewsletterSubscriber.unsubscribe_hash == token_hash(token))
                .with_for_update()
            )
            if subscriber is None:
                raise NewsletterInvalidToken()
            await self._unsubscribe_record(subscriber)

    async def _unsubscribe_record(self, subscriber: NewsletterSubscriber) -> None:
        if subscriber.status == "unsubscribed":
            return
        now = self.auth.clock()
        subscriber.status, subscriber.unsubscribed_at = "unsubscribed", now
        subscriber.unsubscribe_ciphertext = None
        subscriber.version += 1
        subscriber.generation += 1
        await self.session.execute(
            update(NewsletterConfirmation)
            .where(
                NewsletterConfirmation.subscriber_id == subscriber.id,
                NewsletterConfirmation.used_at.is_(None),
            )
            .values(used_at=now)
        )
        await self._discard(subscriber.id)
        await self._event(subscriber, "subscription.unsubscribed")

    async def account_status(self, principal: Principal) -> dict[str, str | None]:
        me = await self.auth.me(principal)
        async with self.session.begin():
            subscriber = await self.session.scalar(
                select(NewsletterSubscriber).where(NewsletterSubscriber.email == me.email)
            )
            return {
                "status": subscriber.status if subscriber else None,
                "language": subscriber.language if subscriber else None,
            }

    async def account_subscribe(self, principal: Principal) -> dict[str, str | None]:
        me = await self.auth.me(principal)
        await self.subscribe(me.email, me.preferred_language)
        return await self.account_status(principal)

    async def account_unsubscribe(self, principal: Principal) -> None:
        me = await self.auth.me(principal)
        async with self.session.begin():
            subscriber = await self.session.scalar(
                select(NewsletterSubscriber)
                .where(NewsletterSubscriber.email == me.email)
                .with_for_update()
            )
            if subscriber is not None:
                await self._unsubscribe_record(subscriber)
