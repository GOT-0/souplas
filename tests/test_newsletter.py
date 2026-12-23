import json
import uuid
from datetime import timedelta

import pytest
from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import DBAPIError

from conftest import AuthDatabase, ReportingActors
from souplas.domains.auth.errors import AuthError
from souplas.domains.auth.security import decrypt, token_hash, utcnow
from souplas.domains.editorial.service import EditorialService
from souplas.domains.identity.rbac import PermissionDenied
from souplas.domains.newsletter.errors import (
    NewsletterError,
    NewsletterInvalidToken,
    NewsletterVersionConflict,
)
from souplas.domains.newsletter.service import NewsletterService
from souplas.domains.newsletter.subscriptions import SubscriptionService
from souplas.models.auth import AuthSession
from souplas.models.identity import UserRole
from souplas.models.newsletter import (
    NewsletterCampaignEvent,
    NewsletterConfirmation,
    NewsletterDelivery,
    NewsletterSubscriber,
    NewsletterSubscriberEvent,
)
from souplas.schemas.editorial import PublicationAction, PublicationResponse
from souplas.schemas.newsletter import (
    CampaignCancel,
    CampaignContent,
    CampaignResponse,
    CampaignUpdate,
)
from test_editorial import publication
from test_editorial_workflow import released


async def confirmation_token(db: AuthDatabase, email: str = "newsletter@example.org") -> str:
    payload = await db.connection.scalar(
        select(NewsletterDelivery.payload_ciphertext)
        .join(NewsletterSubscriber, NewsletterSubscriber.id == NewsletterDelivery.subscriber_id)
        .where(
            NewsletterSubscriber.email == email,
            NewsletterDelivery.kind == "confirmation",
            NewsletterDelivery.status == "pending",
        )
        .order_by(NewsletterDelivery.created_at.desc())
        .limit(1)
    )
    assert payload is not None
    body = json.loads(decrypt(db.settings, payload))["body"]
    return next(line.split("#", 1)[1] for line in body.splitlines() if "#" in line)


async def subscribed(
    db: AuthDatabase, email: str = "newsletter@example.org", language: str = "fr"
) -> tuple[uuid.UUID, str]:
    async with db.service() as auth:
        await SubscriptionService(auth).subscribe(email, language)
    token = await confirmation_token(db, email)
    async with db.service() as auth:
        await SubscriptionService(auth).confirm(token)
    row = (
        await db.connection.execute(
            select(NewsletterSubscriber.id, NewsletterSubscriber.unsubscribe_ciphertext).where(
                NewsletterSubscriber.email == email
            )
        )
    ).one()
    return row.id, decrypt(db.settings, row.unsubscribe_ciphertext)


def content(article: PublicationResponse, **changes: object) -> CampaignContent:
    return CampaignContent.model_validate(
        {
            "language": "fr",
            "subject": "Les nouvelles SouPlas",
            "introduction": "Nos articles de la semaine",
            "publication_ids": [article.id],
            **changes,
        }
    )


async def queued(
    db: AuthDatabase, actors: ReportingActors, article: PublicationResponse
) -> CampaignResponse:
    async with db.service() as auth:
        service = NewsletterService(auth)
        draft = await service.create(actors.editor.principal, content(article))
        return await service.queue(actors.admin.principal, draft.id, draft.version)


@pytest.fixture
async def article(auth_db: AuthDatabase, reporting_actors: ReportingActors) -> PublicationResponse:
    return await released(auth_db, reporting_actors)


async def test_subscription_consent_confirmation_and_encrypted_unsubscribe_link(
    auth_db: AuthDatabase,
) -> None:
    async with auth_db.service() as auth:
        await SubscriptionService(auth).subscribe("NEWSLETTER@example.org", "ht")
    token = await confirmation_token(auth_db)
    row = (
        (await auth_db.connection.execute(select(NewsletterSubscriber.__table__))).mappings().one()
    )
    assert row["status"] == "pending" and row["confirmed_at"] is None
    assert await auth_db.connection.scalar(select(NewsletterConfirmation.token_hash)) == token_hash(
        token
    )
    ciphertext = await auth_db.connection.scalar(select(NewsletterDelivery.payload_ciphertext))
    assert token not in ciphertext and "newsletter@example.org" not in ciphertext
    assert "/newsletter/confirm#" in json.loads(decrypt(auth_db.settings, ciphertext))["body"]
    async with auth_db.service() as auth:
        service = SubscriptionService(auth)
        await service.confirm(token)
        with pytest.raises(NewsletterInvalidToken):
            await service.confirm(token)
    row = (
        (await auth_db.connection.execute(select(NewsletterSubscriber.__table__))).mappings().one()
    )
    assert row["status"] == "active" and row["language"] == "ht" and row["generation"] == 1
    unsubscribe = decrypt(auth_db.settings, row["unsubscribe_ciphertext"])
    assert row["unsubscribe_hash"] == token_hash(unsubscribe)
    assert unsubscribe not in row["unsubscribe_ciphertext"]
    statuses = list(
        await auth_db.connection.scalars(
            select(NewsletterDelivery.status).order_by(NewsletterDelivery.kind)
        )
    )
    assert statuses == ["discarded", "pending"]
    events = list(
        await auth_db.connection.scalars(
            select(NewsletterSubscriberEvent.action).order_by(NewsletterSubscriberEvent.version)
        )
    )
    assert events == ["subscription.requested", "subscription.confirmed"]


async def test_resend_invalidates_old_confirmation_and_expired_or_wrong_links_fail(
    auth_db: AuthDatabase,
) -> None:
    async with auth_db.service() as auth:
        service = SubscriptionService(auth)
        await service.subscribe("newsletter@example.org", "fr")
        old = await confirmation_token(auth_db)
        await service.subscribe("newsletter@example.org", "en")
        new = await confirmation_token(auth_db)
        for token in (old, "invalid-newsletter-token", ""):
            with pytest.raises(NewsletterInvalidToken):
                await service.confirm(token)
        now = utcnow() + timedelta(hours=25)
        auth.clock = lambda: now
        with pytest.raises(NewsletterInvalidToken):
            await service.confirm(new)


async def test_existing_active_subscription_is_not_changed_by_another_request(
    auth_db: AuthDatabase,
) -> None:
    identifier, _ = await subscribed(auth_db)
    async with auth_db.service() as auth:
        await SubscriptionService(auth).subscribe("NEWSLETTER@example.org", "en")
    row = (
        (await auth_db.connection.execute(select(NewsletterSubscriber.__table__))).mappings().one()
    )
    assert row["id"] == identifier and row["language"] == "fr" and row["version"] == 2
    assert (
        await auth_db.connection.scalar(select(func.count()).select_from(NewsletterSubscriber)) == 1
    )


async def test_unsubscribe_is_idempotent_and_resubscribe_requires_new_consent(
    auth_db: AuthDatabase,
) -> None:
    identifier, old_unsubscribe = await subscribed(auth_db)
    async with auth_db.service() as auth:
        service = SubscriptionService(auth)
        await service.unsubscribe(old_unsubscribe)
        await service.unsubscribe(old_unsubscribe)
        with pytest.raises(NewsletterInvalidToken):
            await service.unsubscribe("nonexistent-link")
        await service.subscribe("newsletter@example.org", "en")
        token = await confirmation_token(auth_db)
        await service.confirm(token)
        with pytest.raises(NewsletterInvalidToken):
            await service.unsubscribe(old_unsubscribe)
    row = (
        (await auth_db.connection.execute(select(NewsletterSubscriber.__table__))).mappings().one()
    )
    assert row["id"] == identifier and row["status"] == "active" and row["language"] == "en"
    assert row["generation"] == 3 and row["version"] == 5


async def test_unsubscribe_during_new_pending_consent_invalidates_that_confirmation(
    auth_db: AuthDatabase,
) -> None:
    _, unsubscribe = await subscribed(auth_db)
    async with auth_db.service() as auth:
        service = SubscriptionService(auth)
        await service.unsubscribe(unsubscribe)
        await service.subscribe("newsletter@example.org", "fr")
        token = await confirmation_token(auth_db)
        await service.unsubscribe(unsubscribe)
        with pytest.raises(NewsletterInvalidToken):
            await service.confirm(token)


async def test_address_throttling_preserves_last_valid_link(auth_db: AuthDatabase) -> None:
    async with auth_db.service() as auth:
        service = SubscriptionService(auth)
        for _ in range(3):
            await service.subscribe("newsletter@example.org", "fr")
        token = await confirmation_token(auth_db)
        await service.subscribe("newsletter@example.org", "en")
        assert await confirmation_token(auth_db) == token
        await service.confirm(token)
    assert await auth_db.connection.scalar(select(NewsletterSubscriber.language)) == "fr"
    assert (
        await auth_db.connection.scalar(select(func.count()).select_from(NewsletterConfirmation))
        == 3
    )


async def test_campaign_sources_revisions_and_language_filtered_consented_audience(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    await subscribed(auth_db)
    await subscribed(auth_db, "other@example.org", "ht")
    async with auth_db.service() as auth:
        await SubscriptionService(auth).subscribe("pending@example.org", "fr")
        service = NewsletterService(auth)
        draft = await service.create(reporting_actors.editor.principal, content(article))
        assert draft.status == "draft" and draft.version == 1
        assert draft.articles[0].source_revision == article.published_version
        changed = await service.update(
            reporting_actors.editor.principal,
            draft.id,
            CampaignUpdate(
                expected_version=1, **content(article, subject="Edition revue").model_dump()
            ),
        )
        assert changed.version == 2
        with pytest.raises(NewsletterVersionConflict):
            await service.queue(reporting_actors.admin.principal, draft.id, 1)
        released_campaign = await service.queue(reporting_actors.admin.principal, draft.id, 2)
        assert released_campaign.recipient_count == 1 and released_campaign.deliveries == {
            "pending": 1
        }
        with pytest.raises(NewsletterError):
            await service.queue(
                reporting_actors.admin.principal, draft.id, released_campaign.version
            )
        with pytest.raises(NewsletterError):
            await service.update(
                reporting_actors.editor.principal,
                draft.id,
                CampaignUpdate(
                    expected_version=released_campaign.version, **content(article).model_dump()
                ),
            )
        events = await service.events(reporting_actors.editor.principal, draft.id, 20, 0)
        assert [e.action for e in events] == [
            "campaign.created",
            "campaign.updated",
            "campaign.queued",
        ]
        assert events[0].details["snapshot"]["subject"] == "Les nouvelles SouPlas"
        assert len(await service.list_campaigns(reporting_actors.editor.principal, 20, 0)) == 1
    encrypted = await auth_db.connection.scalar(
        select(NewsletterDelivery.payload_ciphertext).where(NewsletterDelivery.kind == "campaign")
    )
    payload = json.loads(decrypt(auth_db.settings, encrypted))
    assert payload["recipient"] == "newsletter@example.org"
    assert "Notes originales" not in payload["body"] and "Article redige" not in payload["body"]
    assert (
        "/publications/fr/acces-eau" in payload["body"]
        and "/newsletter/unsubscribe#" in payload["body"]
    )


async def test_campaign_rejects_drafts_unpublished_language_and_empty_audience(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    draft_article = await publication(auth_db, reporting_actors, "brouillon")
    async with auth_db.service() as auth:
        service = NewsletterService(auth)
        for data in (
            content(draft_article),
            content(article, language="ht"),
            content(article, publication_ids=[uuid.uuid4()]),
        ):
            with pytest.raises(NewsletterError):
                await service.create(reporting_actors.editor.principal, data)
        draft = await service.create(reporting_actors.editor.principal, content(article))
        with pytest.raises(NewsletterError):
            await service.queue(reporting_actors.admin.principal, draft.id, 1)
        assert (await service.get(reporting_actors.editor.principal, draft.id)).version == 1


async def test_campaign_checks_live_article_again_when_queued(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    await subscribed(auth_db)
    async with auth_db.service() as auth:
        service = NewsletterService(auth)
        campaign = await service.create(reporting_actors.editor.principal, content(article))
        await EditorialService(auth).withdraw(
            reporting_actors.super_admin.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Retrait"),
        )
        with pytest.raises(NewsletterError):
            await service.queue(reporting_actors.admin.principal, campaign.id, 1)


async def test_admin_cannot_release_a_campaign_they_created_or_edited(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    await subscribed(auth_db)
    async with auth_db.service() as auth:
        service = NewsletterService(auth)
        own = await service.create(reporting_actors.admin.principal, content(article))
        with pytest.raises(PermissionDenied):
            await service.queue(reporting_actors.admin.principal, own.id, 1)
        edited = await service.create(reporting_actors.editor.principal, content(article))
        await service.update(
            reporting_actors.admin.principal,
            edited.id,
            CampaignUpdate(expected_version=1, **content(article).model_dump()),
        )
        with pytest.raises(PermissionDenied):
            await service.queue(reporting_actors.admin.principal, edited.id, 2)
    await auth_db.grant_super_admin(reporting_actors.admin.principal.user_id)
    async with auth_db.service() as auth:
        queued = await NewsletterService(auth).queue(
            reporting_actors.admin.principal, own.id, 1
        )
        assert queued.status == "queued"
    details = await auth_db.connection.scalar(
        select(NewsletterCampaignEvent.details).where(
            NewsletterCampaignEvent.campaign_id == own.id,
            NewsletterCampaignEvent.action == "campaign.queued",
        )
    )
    assert details is not None and details["super_admin_override"] is True


@pytest.mark.parametrize("role", ["reader", "reporter"])
async def test_campaign_operations_require_explicit_staff_permissions(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
    role: str,
) -> None:
    actor = getattr(reporting_actors, role)
    async with auth_db.service() as auth:
        service = NewsletterService(auth)
        with pytest.raises(PermissionDenied):
            await service.create(actor.principal, content(article))
        with pytest.raises(PermissionDenied):
            await service.list_campaigns(actor.principal, 20, 0)
        with pytest.raises(PermissionDenied):
            await service.subscribers(actor.principal, None, None, 20, 0)


async def test_editor_cannot_release_or_read_subscriber_addresses(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    identifier, _ = await subscribed(auth_db)
    async with auth_db.service() as auth:
        service = NewsletterService(auth)
        campaign = await service.create(reporting_actors.editor.principal, content(article))
        with pytest.raises(PermissionDenied):
            await service.queue(reporting_actors.editor.principal, campaign.id, 1)
        with pytest.raises(PermissionDenied):
            await service.subscribers(reporting_actors.editor.principal, None, None, 20, 0)
        with pytest.raises(PermissionDenied):
            await service.subscription_events(reporting_actors.editor.principal, identifier, 20, 0)
        rows = await service.subscribers(reporting_actors.admin.principal, "active", "fr", 20, 0)
        assert [row.id for row in rows] == [identifier]
        assert "unsubscribe_hash" not in rows[0].model_dump()
        assert (
            len(
                await service.subscription_events(
                    reporting_actors.admin.principal, identifier, 20, 0
                )
            )
            == 2
        )


@pytest.mark.parametrize("revocation", ["session", "role"])
async def test_campaign_authorization_rechecks_revocation(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
    revocation: str,
) -> None:
    actor = reporting_actors.admin
    if revocation == "role":
        await auth_db.connection.execute(
            update(UserRole)
            .where(UserRole.user_id == actor.principal.user_id)
            .values(revoked_at=utcnow())
        )
    else:
        await auth_db.connection.execute(
            update(AuthSession)
            .where(AuthSession.id == actor.principal.session_id)
            .values(revoked_at=utcnow())
        )
    expected = {"role": PermissionDenied, "session": AuthError}[revocation]
    async with auth_db.service() as auth:
        with pytest.raises(expected):
            await NewsletterService(auth).create(actor.principal, content(article))


async def test_unsubscribe_and_cancel_scrub_unsent_deliveries(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    _, unsubscribe = await subscribed(auth_db)
    campaign = await queued(auth_db, reporting_actors, article)
    async with auth_db.service() as auth:
        await SubscriptionService(auth).unsubscribe(unsubscribe)
        service = NewsletterService(auth)
        assert (await service.get(reporting_actors.editor.principal, campaign.id)).deliveries == {
            "discarded": 1
        }
        cancelled = await service.cancel(
            reporting_actors.admin.principal,
            campaign.id,
            CampaignCancel(expected_version=2, reason="Annulation"),
        )
        assert cancelled.status == "cancelled" and cancelled.version == 3
        with pytest.raises(NewsletterError):
            await service.cancel(
                reporting_actors.admin.principal,
                campaign.id,
                CampaignCancel(expected_version=3, reason="Encore"),
            )
    assert (
        await auth_db.connection.scalar(
            select(func.count())
            .select_from(NewsletterDelivery)
            .where(NewsletterDelivery.payload_ciphertext.is_not(None))
        )
        == 0
    )


async def test_campaign_queue_failure_rolls_back_status_deliveries_and_audit(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await subscribed(auth_db)
    async with auth_db.service() as auth:
        service = NewsletterService(auth)
        campaign = await service.create(reporting_actors.editor.principal, content(article))
        original = service._record

        async def failure(*args: object, **kwargs: object) -> None:
            await original(*args, **kwargs)
            raise RuntimeError("Simulated campaign failure")

        monkeypatch.setattr(service, "_record", failure)
        with pytest.raises(RuntimeError, match="Simulated"):
            await service.queue(reporting_actors.admin.principal, campaign.id, 1)
        assert (await service.get(reporting_actors.editor.principal, campaign.id)).status == "draft"
    assert (
        await auth_db.connection.scalar(
            select(func.count())
            .select_from(NewsletterDelivery)
            .where(NewsletterDelivery.kind == "campaign")
        )
        == 0
    )
    assert (
        await auth_db.connection.scalar(select(func.count()).select_from(NewsletterCampaignEvent))
        == 1
    )


async def test_confirmation_failure_rolls_back_consent_and_welcome_mail(
    auth_db: AuthDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with auth_db.service() as auth:
        service = SubscriptionService(auth)
        await service.subscribe("newsletter@example.org", "fr")
        token = await confirmation_token(auth_db)
        original = service._event

        async def failure(*args: object, **kwargs: object) -> None:
            await original(*args, **kwargs)
            raise RuntimeError("Simulated consent failure")

        monkeypatch.setattr(service, "_event", failure)
        with pytest.raises(RuntimeError, match="Simulated"):
            await service.confirm(token)
        assert await auth_db.connection.scalar(select(NewsletterSubscriber.status)) == "pending"
        assert await auth_db.connection.scalar(select(NewsletterConfirmation.used_at)) is None
        monkeypatch.setattr(service, "_event", original)
        await service.confirm(token)


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM newsletter_subscribers",
        "UPDATE newsletter_subscribers SET email = 'other@example.org'",
        "DELETE FROM newsletter_subscriber_events",
        "UPDATE newsletter_subscriber_events SET details = '{}'::jsonb",
        "DELETE FROM newsletter_campaign_events",
        "UPDATE newsletter_campaign_events SET details = '{}'::jsonb",
        "DELETE FROM newsletter_campaigns",
        "UPDATE newsletter_campaigns SET subject = 'Rewrite', version = version + 1",
        "DELETE FROM newsletter_articles",
        "UPDATE newsletter_articles SET title = 'Rewrite'",
        "DELETE FROM newsletter_deliveries",
        "UPDATE newsletter_deliveries SET generation = generation + 1",
    ],
)
async def test_postgresql_preserves_consent_campaign_content_and_audit(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
    sql: str,
) -> None:
    await subscribed(auth_db)
    await queued(auth_db, reporting_actors, article)
    with pytest.raises(DBAPIError):
        async with auth_db.connection.begin_nested():
            await auth_db.connection.execute(text(sql))


async def test_downgrade_refuses_to_destroy_newsletter_history(auth_db: AuthDatabase) -> None:
    await subscribed(auth_db)

    def check(connection: object) -> None:
        module = (
            ScriptDirectory.from_config(Config("alembic.ini"))
            .get_revision("0009_newsletter")
            .module
        )
        with Operations.context(MigrationContext.configure(connection)):
            with pytest.raises(RuntimeError, match="must be preserved"):
                module.downgrade()

    await auth_db.connection.run_sync(check)


async def test_audience_limit_refuses_partial_campaign_queue(
    auth_db: AuthDatabase,
    reporting_actors: ReportingActors,
    article: PublicationResponse,
) -> None:
    await subscribed(auth_db)
    await subscribed(auth_db, "other@example.org")
    async with auth_db.service() as auth:
        auth.settings = auth.settings.model_copy(update={"newsletter_max_recipients": 1})
        service = NewsletterService(auth)
        campaign = await service.create(reporting_actors.editor.principal, content(article))
        with pytest.raises(NewsletterError):
            await service.queue(reporting_actors.admin.principal, campaign.id, 1)
        summary = await service.get(reporting_actors.editor.principal, campaign.id)
        assert summary.status == "draft" and summary.deliveries == {}


async def test_editorial_downgrade_guard_preserves_newsletter_catalogue(
    auth_db: AuthDatabase,
) -> None:
    schema = await auth_db.connection.scalar(text("SELECT current_schema()"))
    assert schema.startswith("auth_test_")
    before = list(
        (
            await auth_db.connection.execute(
                text("SELECT id,code FROM permissions WHERE code LIKE 'newsletter.%' ORDER BY code")
            )
        ).all()
    )

    def migrate(connection: object) -> None:
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        config.attributes["version_table_schema"] = schema
        with pytest.raises(RuntimeError, match="must not be discarded"):
            command.downgrade(config, "0008_community")

    await auth_db.connection.run_sync(migrate)
    after = list(
        (
            await auth_db.connection.execute(
                text("SELECT id,code FROM permissions WHERE code LIKE 'newsletter.%' ORDER BY code")
            )
        ).all()
    )
    assert after == before
