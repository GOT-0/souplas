import json
import smtplib
import uuid
from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from sqlalchemy import select

from conftest import AuthDatabase, ReportingActors
from souplas.core.config import Settings
from souplas.domains.auth.security import decrypt, utcnow
from souplas.domains.editorial.service import EditorialService
from souplas.domains.newsletter import mail
from souplas.domains.newsletter.service import NewsletterService
from souplas.domains.newsletter.subscriptions import SubscriptionService
from souplas.models.newsletter import NewsletterDelivery
from souplas.schemas.editorial import PublicationAction, PublicationResponse
from souplas.schemas.newsletter import CampaignCancel
from test_editorial_workflow import released
from test_media import publish_article
from test_newsletter import confirmation_token, queued, subscribed


def smtp_settings(db: AuthDatabase) -> Settings:
    return db.settings.model_copy(
        update={"smtp_host": "smtp.example.org", "smtp_from": "news@example.org"}
    )


@pytest.fixture
async def article(auth_db: AuthDatabase, reporting_actors: ReportingActors) -> PublicationResponse:
    return await released(auth_db, reporting_actors)


async def test_smtp_delivery_uses_persistent_queue_scrubs_payload_and_does_not_repeat(
    auth_db: AuthDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with auth_db.service() as auth:
        await SubscriptionService(auth).subscribe("newsletter@example.org", "fr")
    delivered = []
    monkeypatch.setattr(mail, "deliver_smtp", lambda settings, payload: delivered.append(payload))
    assert await mail.send_newsletter_mail(smtp_settings(auth_db), auth_db.factory) == 1
    row = (await auth_db.connection.execute(select(NewsletterDelivery.__table__))).mappings().one()
    assert row["status"] == "sent" and row["attempts"] == 1 and row["payload_ciphertext"] is None
    assert row["delivered_at"] is not None and row["lease_id"] is None
    assert delivered[0]["message_id"] == f"<{row['id']}@example.org>"
    assert await mail.send_newsletter_mail(smtp_settings(auth_db), auth_db.factory) == 0
    assert len(delivered) == 1


async def test_missing_smtp_leaves_queue_untouched(
    auth_db: AuthDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with auth_db.service() as auth:
        await SubscriptionService(auth).subscribe("newsletter@example.org", "fr")
    smtp = MagicMock()
    monkeypatch.setattr(mail, "deliver_smtp", smtp)
    assert await mail.send_newsletter_mail(auth_db.settings, auth_db.factory) == 0
    assert await auth_db.connection.scalar(select(NewsletterDelivery.attempts)) == 0
    smtp.assert_not_called()


async def test_smtp_failure_retries_with_backoff_and_stops_after_five_attempts(
    auth_db: AuthDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with auth_db.service() as auth:
        await SubscriptionService(auth).subscribe("newsletter@example.org", "fr")
    now = utcnow()
    attempts = []

    def failed_delivery(settings: Settings, payload: dict[str, str]) -> None:
        attempts.append(payload)
        raise smtplib.SMTPException("Private provider response must not be stored")

    monkeypatch.setattr(mail, "deliver_smtp", failed_delivery)
    for attempt in range(1, 6):
        assert (
            await mail.send_newsletter_mail(
                smtp_settings(auth_db), auth_db.factory, clock=lambda current=now: current
            )
            == 0
        )
        row = (
            (await auth_db.connection.execute(select(NewsletterDelivery.__table__)))
            .mappings()
            .one()
        )
        assert row["attempts"] == attempt and row["last_error"] == "SMTPException"
        if attempt < 5:
            assert row["status"] == "pending" and row["payload_ciphertext"] is not None
            assert row["next_attempt_at"] == now + timedelta(seconds=60 * 2 ** (attempt - 1))
            assert (
                await mail.send_newsletter_mail(
                    smtp_settings(auth_db), auth_db.factory, clock=lambda current=now: current
                )
                == 0
            )
            now = row["next_attempt_at"]
        else:
            assert row["status"] == "failed" and row["payload_ciphertext"] is None
    assert len(attempts) == 5
    assert len({payload["message_id"] for payload in attempts}) == 1


async def test_expired_confirmation_mail_is_discarded_without_smtp(
    auth_db: AuthDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with auth_db.service() as auth:
        await SubscriptionService(auth).subscribe("newsletter@example.org", "fr")
    smtp = MagicMock()
    monkeypatch.setattr(mail, "deliver_smtp", smtp)
    now = utcnow() + timedelta(hours=25)
    assert (
        await mail.send_newsletter_mail(smtp_settings(auth_db), auth_db.factory, clock=lambda: now)
        == 0
    )
    assert await auth_db.connection.scalar(select(NewsletterDelivery.last_error)) == "expired"
    smtp.assert_not_called()


async def test_expired_lease_can_be_reclaimed_and_live_lease_prevents_another_claim(
    auth_db: AuthDatabase,
) -> None:
    async with auth_db.service() as auth:
        await SubscriptionService(auth).subscribe("newsletter@example.org", "fr")
    now = utcnow()
    available, first = await mail._claim(auth_db.factory, now, set())
    assert available and first is not None
    available, second = await mail._claim(auth_db.factory, now, set())
    assert not available and second is None
    available, recovered = await mail._claim(auth_db.factory, now + timedelta(minutes=3), set())
    assert available and recovered is not None
    assert recovered[0] == first[0] and recovered[1] != first[1]
    assert await auth_db.connection.scalar(select(NewsletterDelivery.attempts)) == 2


async def test_obsolete_confirmation_is_never_delivered(
    auth_db: AuthDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with auth_db.service() as auth:
        service = SubscriptionService(auth)
        await service.subscribe("newsletter@example.org", "fr")
        old = await confirmation_token(auth_db)
        await service.subscribe("newsletter@example.org", "en")
        current = await confirmation_token(auth_db)
    payloads = []
    monkeypatch.setattr(mail, "deliver_smtp", lambda settings, payload: payloads.append(payload))
    assert await mail.send_newsletter_mail(smtp_settings(auth_db), auth_db.factory) == 1
    assert current in payloads[0]["body"] and old not in payloads[0]["body"]


async def test_campaign_and_welcome_are_delivered_only_to_confirmed_subscribers(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, unsubscribe = await subscribed(auth_db)
    campaign = await queued(auth_db, reporting_actors, article)
    payloads = []
    monkeypatch.setattr(mail, "deliver_smtp", lambda settings, payload: payloads.append(payload))
    assert await mail.send_newsletter_mail(smtp_settings(auth_db), auth_db.factory) == 2
    assert all(
        payload["recipient"] == "newsletter@example.org" and unsubscribe in payload["body"]
        for payload in payloads
    )
    async with auth_db.service() as auth:
        summary = await NewsletterService(auth).get(reporting_actors.editor.principal, campaign.id)
        assert summary.deliveries == {"sent": 1}


@pytest.mark.parametrize("action", ["unsubscribe", "cancel", "withdraw", "republish"])
async def test_sender_skips_unsubscribed_cancelled_or_withdrawn_content(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
    monkeypatch: pytest.MonkeyPatch,
    action: str,
) -> None:
    _, unsubscribe = await subscribed(auth_db)
    campaign = await queued(auth_db, reporting_actors, article)
    async with auth_db.service() as auth:
        if action == "unsubscribe":
            await SubscriptionService(auth).unsubscribe(unsubscribe)
        elif action == "cancel":
            await NewsletterService(auth).cancel(
                reporting_actors.admin.principal,
                campaign.id,
                CampaignCancel(expected_version=2, reason="Annulation"),
            )
        elif action == "withdraw":
            await EditorialService(auth).withdraw(
                reporting_actors.super_admin.principal,
                article.id,
                PublicationAction(expected_version=article.version, reason="Retrait"),
            )
        else:
            article = await EditorialService(auth).reopen(
                reporting_actors.editor.principal,
                article.id,
                PublicationAction(expected_version=article.version, reason="Nouvelle edition"),
            )
    if action == "republish":
        await publish_article(auth_db, reporting_actors, article)
    payloads = []
    monkeypatch.setattr(mail, "deliver_smtp", lambda settings, payload: payloads.append(payload))
    assert await mail.send_newsletter_mail(smtp_settings(auth_db), auth_db.factory) == (
        0 if action == "unsubscribe" else 1
    )
    assert all(payload["subject"] != campaign.subject for payload in payloads)
    row = (
        (
            await auth_db.connection.execute(
                select(NewsletterDelivery.__table__).where(
                    NewsletterDelivery.campaign_id == campaign.id
                )
            )
        )
        .mappings()
        .one()
    )
    assert row["status"] == "discarded" and row["payload_ciphertext"] is None


async def test_stale_worker_cannot_acknowledge_a_newer_lease(
    auth_db: AuthDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with auth_db.service() as auth:
        await SubscriptionService(auth).subscribe("newsletter@example.org", "fr")
    now = utcnow()
    recovered = []

    async def after_lease_expiry(function: object, *args: object) -> None:
        available, claim = await mail._claim(auth_db.factory, now + timedelta(minutes=3), set())
        assert available and claim is not None
        recovered.append(claim)

    monkeypatch.setattr(mail.asyncio, "to_thread", after_lease_expiry)
    assert (
        await mail.send_newsletter_mail(smtp_settings(auth_db), auth_db.factory, clock=lambda: now)
        == 0
    )
    row = (await auth_db.connection.execute(select(NewsletterDelivery.__table__))).mappings().one()
    assert row["status"] == "pending" and row["lease_id"] == recovered[0][1]
    assert row["attempts"] == 2 and row["delivered_at"] is None


async def test_unsubscribe_during_inflight_smtp_does_not_reactivate_delivery(
    auth_db: AuthDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, unsubscribe = await subscribed(auth_db)

    async def unsubscribe_inflight(function: object, *args: object) -> None:
        async with auth_db.service() as auth:
            await SubscriptionService(auth).unsubscribe(unsubscribe)

    monkeypatch.setattr(mail.asyncio, "to_thread", unsubscribe_inflight)
    assert await mail.send_newsletter_mail(smtp_settings(auth_db), auth_db.factory) == 0
    statuses = set(await auth_db.connection.scalars(select(NewsletterDelivery.status)))
    assert statuses == {"discarded"}


async def test_confirmation_payload_has_no_plain_token_columns(auth_db: AuthDatabase) -> None:
    async with auth_db.service() as auth:
        await SubscriptionService(auth).subscribe("newsletter@example.org", "fr")
    row = (await auth_db.connection.execute(select(NewsletterDelivery.__table__))).mappings().one()
    assert "token" not in row and "body" not in row and "recipient" not in row
    payload = json.loads(decrypt(auth_db.settings, row["payload_ciphertext"]))
    assert payload["recipient"] == "newsletter@example.org"
    assert isinstance(row["id"], uuid.UUID)


async def test_repeated_worker_crashes_exhaust_the_lease_retry_budget(
    auth_db: AuthDatabase,
) -> None:
    async with auth_db.service() as auth:
        await SubscriptionService(auth).subscribe("newsletter@example.org", "fr")
    now = utcnow()
    for _ in range(5):
        available, claim = await mail._claim(auth_db.factory, now, set())
        assert available and claim is not None
        now += timedelta(minutes=3)
    available, claim = await mail._claim(auth_db.factory, now, set())
    assert available and claim is None
    row = (await auth_db.connection.execute(select(NewsletterDelivery.__table__))).mappings().one()
    assert row["status"] == "failed" and row["attempts"] == 5
    assert row["payload_ciphertext"] is None and row["lease_id"] is None


async def test_successful_retry_scrubs_payload_and_keeps_stable_message_id(
    auth_db: AuthDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with auth_db.service() as auth:
        await SubscriptionService(auth).subscribe("newsletter@example.org", "fr")
    delivered = []

    def transport(settings: Settings, payload: dict[str, str]) -> None:
        delivered.append(payload)
        if len(delivered) == 1:
            raise smtplib.SMTPException("Temporary failure")

    monkeypatch.setattr(mail, "deliver_smtp", transport)
    now = utcnow()
    assert (
        await mail.send_newsletter_mail(smtp_settings(auth_db), auth_db.factory, clock=lambda: now)
        == 0
    )
    now += timedelta(seconds=61)
    assert (
        await mail.send_newsletter_mail(smtp_settings(auth_db), auth_db.factory, clock=lambda: now)
        == 1
    )
    assert delivered[0]["message_id"] == delivered[1]["message_id"]
    row = (await auth_db.connection.execute(select(NewsletterDelivery.__table__))).mappings().one()
    assert (
        row["status"] == "sent" and row["last_error"] is None and row["payload_ciphertext"] is None
    )
