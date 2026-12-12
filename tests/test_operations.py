import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from pydantic import ValidationError
from sqlalchemy import Connection, delete, func, select, update
from sqlalchemy.exc import DBAPIError

from souplas.api.dependencies import get_auth_service, get_public_advertising_service
from souplas.domains.advertising.errors import AdvertisingError, AdvertisingVersionConflict
from souplas.domains.advertising.service import AdvertisingService, PublicAdvertisingService
from souplas.domains.analytics.audit import AuditService
from souplas.domains.analytics.errors import (
    AnalyticsError,
    AnalyticsNotFound,
    AnalyticsVersionConflict,
)
from souplas.domains.analytics.service import AnalyticsService
from souplas.domains.auth.security import token_hash
from souplas.domains.editorial.service import EditorialService
from souplas.domains.identity.rbac import PermissionDenied
from souplas.domains.media.errors import MediaError, MediaNotFound
from souplas.domains.media.service import MediaService, PublicMediaService
from souplas.main import create_app
from souplas.models.advertising import Advertisement, AdvertisementEvent
from souplas.models.analytics import AnalyticsDailyCount, AnalyticsReceipt
from souplas.models.auth import AuthSession
from souplas.models.identity import Permission, Role, RolePermission
from souplas.models.media import MediaAsset
from souplas.schemas.advertising import (
    AdvertisementAction,
    AdvertisementContent,
    AdvertisementUpdate,
)
from souplas.schemas.editorial import PublicationAction
from test_editorial_workflow import released
from test_media import upload_image


def content(**overrides):
    now = datetime.now(UTC)
    values = dict(
        advertiser_name="Partenaire test",
        headline="Annonce test",
        destination_url="https://example.invalid/offre",
        language="fr",
        placement="homepage",
        starts_at=now - timedelta(hours=1),
        ends_at=now + timedelta(days=3),
    )
    return AdvertisementContent(**(values | overrides))


def action(version):
    return AdvertisementAction(expected_version=version, reason="Decision documentee")


async def ad(db, actors, **overrides):
    async with db.service() as auth:
        return await AdvertisingService(auth).create(actors.editor.principal, content(**overrides))


async def active_ad(db, actors, **overrides):
    row = await ad(db, actors, **overrides)
    async with db.service() as auth:
        return await AdvertisingService(auth).transition(
            actors.admin.principal, row.id, "activate", action(row.version)
        )


@pytest.mark.parametrize(
    "url",
    [
        "http://example.invalid",
        "https://user:pass@example.invalid",
        "https://example.invalid?a=1",
        "https://example.invalid/#a",
    ],
)
def test_ad_destination_rejects_unsafe_urls(url):
    data = content().model_dump()
    data["destination_url"] = url
    with pytest.raises(ValidationError):
        AdvertisementContent(**data)


@pytest.mark.parametrize(
    "change",
    [
        {"ends_at": datetime.now(UTC) - timedelta(days=5)},
        {"media_id": uuid.uuid4()},
        {"alt_text": "Image"},
        {"priority": 101},
        {"starts_at": datetime.now()},
    ],
)
def test_ad_content_constraints(change):
    data = content().model_dump() | change
    with pytest.raises(ValidationError):
        AdvertisementContent(**data)


async def test_ad_lifecycle_versions_and_independent_activation(auth_db, reporting_actors):
    actors = reporting_actors
    row = await ad(auth_db, actors)
    async with auth_db.service() as auth:
        service = AdvertisingService(auth)
        with pytest.raises(PermissionDenied):
            await service.transition(actors.editor.principal, row.id, "activate", action(1))
        with pytest.raises(AdvertisingVersionConflict):
            await service.transition(actors.admin.principal, row.id, "activate", action(7))
        row = await service.transition(actors.admin.principal, row.id, "activate", action(1))
        with pytest.raises(AdvertisingError):
            await service.update(
                actors.editor.principal,
                row.id,
                AdvertisementUpdate(**content().model_dump(), expected_version=2),
            )
        row = await service.transition(actors.admin.principal, row.id, "pause", action(2))
        row = await service.update(
            actors.editor.principal,
            row.id,
            AdvertisementUpdate(**content().model_dump(), expected_version=3),
        )
        assert row.status == "draft" and row.activated_by is None
        row = await service.transition(actors.admin.principal, row.id, "activate", action(4))
        row = await service.transition(actors.admin.principal, row.id, "archive", action(5))
        with pytest.raises(AdvertisingError):
            await service.transition(actors.admin.principal, row.id, "activate", action(6))
    events = list(
        await auth_db.connection.scalars(
            select(AdvertisementEvent.details)
            .where(AdvertisementEvent.advertisement_id == row.id)
            .order_by(AdvertisementEvent.version)
        )
    )
    assert len(events) == 6 and events[0]["snapshot"]["status"] == "draft"


async def test_any_historical_content_contributor_cannot_activate(auth_db, reporting_actors):
    actors = reporting_actors
    row = await ad(auth_db, actors)
    async with auth_db.service() as auth:
        service = AdvertisingService(auth)
        row = await service.update(
            actors.admin.principal,
            row.id,
            AdvertisementUpdate(**content().model_dump(), expected_version=1),
        )
        row = await service.update(
            actors.editor.principal,
            row.id,
            AdvertisementUpdate(**content().model_dump(), expected_version=2),
        )
        with pytest.raises(PermissionDenied):
            await service.transition(actors.admin.principal, row.id, "activate", action(3))
    await auth_db.grant_super_admin(actors.admin.principal.user_id)
    async with auth_db.service() as auth:
        activated = await AdvertisingService(auth).transition(
            actors.admin.principal, row.id, "activate", action(3)
        )
        assert activated.status == "active"
    details = await auth_db.connection.scalar(
        select(AdvertisementEvent.details).where(
            AdvertisementEvent.advertisement_id == row.id,
            AdvertisementEvent.action == "advertisement.activated",
        )
    )
    assert details is not None and details["super_admin_override"] is True

    def downgrade(sync_connection: Connection) -> None:
        revision = ScriptDirectory.from_config(Config("alembic.ini")).get_revision(
            "0017_super_admin_reviews"
        )
        assert revision is not None
        with Operations.context(MigrationContext.configure(sync_connection)):
            revision.module.downgrade()

    with pytest.raises(RuntimeError, match="self-review and its audit history"):
        await auth_db.connection.run_sync(downgrade)


@pytest.mark.parametrize("role", ["reader", "reporter", "other"])
async def test_ad_rbac_denies_read_and_write(auth_db, reporting_actors, role):
    async with auth_db.service() as auth:
        service = AdvertisingService(auth)
        principal = getattr(reporting_actors, role).principal
        with pytest.raises(PermissionDenied):
            await service.create(principal, content())
        with pytest.raises(PermissionDenied):
            await service.list_campaigns(principal, 20, 0)


async def test_revoked_session_cannot_write_ad(auth_db, reporting_actors):
    actor = reporting_actors.editor
    await auth_db.connection.execute(
        update(AuthSession)
        .where(AuthSession.id == actor.principal.session_id)
        .values(revoked_at=datetime.now(UTC))
    )
    from souplas.domains.auth.errors import AuthError

    async with auth_db.service() as auth:
        with pytest.raises(AuthError):
            await AdvertisingService(auth).create(actor.principal, content())


async def test_public_ads_schedule_language_placement_priority(auth_db, reporting_actors):
    low = await active_ad(auth_db, reporting_actors)
    high = await active_ad(auth_db, reporting_actors, priority=90)
    await ad(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        public = PublicAdvertisingService(auth.session, auth)
        rows = await public.placements("homepage", "fr", 10)
        assert [row.id for row in rows] == [high.id, low.id]
        assert len(await public.placements("homepage", "fr", 1)) == 1
        assert await public.placements("article", "fr", 10) == []
        assert await public.placements("homepage", "ht", 10) == []
        auth.clock = lambda: low.starts_at - timedelta(seconds=1)
        assert await public.placements("homepage", "fr", 10) == []
        auth.clock = lambda: low.ends_at + timedelta(seconds=1)
        assert await public.placements("homepage", "fr", 10) == []


async def test_expired_ad_cannot_activate(auth_db, reporting_actors):
    row = await ad(auth_db, reporting_actors, ends_at=datetime.now(UTC) + timedelta(seconds=5))
    async with auth_db.service() as auth:
        auth.clock = lambda: row.ends_at
        with pytest.raises(AdvertisingError):
            await AdvertisingService(auth).transition(
                reporting_actors.admin.principal, row.id, "activate", action(1)
            )


async def test_ad_images_visibility_and_archive_protection(auth_db, reporting_actors):
    actors = reporting_actors
    asset = await upload_image(auth_db, actors)
    row = await ad(auth_db, actors, media_id=asset.id, alt_text="Illustration")
    async with auth_db.service() as auth:
        with pytest.raises(MediaNotFound):
            await PublicMediaService(auth.session, auth.settings).content(asset.id)
        with pytest.raises(MediaError):
            await MediaService(auth).archive(
                actors.admin.principal,
                asset.id,
                PublicationAction(expected_version=1, reason="Archivage"),
            )
        row = await AdvertisingService(auth).transition(
            actors.admin.principal, row.id, "activate", action(1)
        )
        public = PublicAdvertisingService(auth.session, auth)
        assert (await public.placements("homepage", "fr", 3))[0].image.credit == asset.credit
        assert (await PublicMediaService(auth.session, auth.settings).content(asset.id))[
            1
        ] == "image/png"
        row = await AdvertisingService(auth).transition(
            actors.admin.principal, row.id, "archive", action(2)
        )
        with pytest.raises(MediaNotFound):
            await PublicMediaService(auth.session, auth.settings).content(asset.id)
        await MediaService(auth).archive(
            actors.admin.principal,
            asset.id,
            PublicationAction(expected_version=1, reason="Archivage"),
        )


async def test_missing_or_archived_image_rejected(auth_db, reporting_actors):
    with pytest.raises(AdvertisingError):
        await ad(auth_db, reporting_actors, media_id=uuid.uuid4(), alt_text="Image")
    asset = await upload_image(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        await MediaService(auth).archive(
            reporting_actors.admin.principal,
            asset.id,
            PublicationAction(expected_version=1, reason="Archivage"),
        )
    with pytest.raises(AdvertisingError):
        await ad(auth_db, reporting_actors, media_id=asset.id, alt_text="Image")


async def test_article_receipt_count_idempotence_hash_and_timezone(auth_db, reporting_actors):
    article = await released(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        auth.clock = lambda: datetime(2026, 10, 8, 3, 59, tzinfo=UTC)
        service = AnalyticsService(auth)
        receipt = await service.receipt(article.id, "fr")
        assert (await service.record(receipt.token, "article.view")).recorded
        assert not (await service.record(receipt.token, "article.view")).recorded
        stored = await auth_db.connection.scalar(select(AnalyticsReceipt.token_hash))
        assert stored == token_hash(receipt.token) and stored != receipt.token
        rows = await service.daily(
            reporting_actors.editor.principal,
            False,
            datetime(2026, 10, 7).date(),
            datetime(2026, 10, 8).date(),
            "fr",
            article.id,
            20,
            0,
        )
        assert rows[0].day.isoformat() == "2026-10-07" and rows[0].views == 1
        auth.clock = lambda: datetime(2026, 10, 8, 4, 1, tzinfo=UTC)
        other = await service.receipt(article.id, "fr")
        await service.record(other.token, "article.view")
        rows = await service.daily(
            reporting_actors.editor.principal,
            False,
            datetime(2026, 10, 7).date(),
            datetime(2026, 10, 8).date(),
            None,
            None,
            20,
            0,
        )
        assert [r.day.isoformat() for r in rows] == ["2026-10-08", "2026-10-07"]


async def test_ad_measurement_impression_before_click_and_duplicates(auth_db, reporting_actors):
    row = await active_ad(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        service = AnalyticsService(auth)
        receipt = await service.receipt(row.id, "fr", row.version)
        with pytest.raises(AnalyticsError):
            await service.record(receipt.token, "ad.click")
        with pytest.raises(AnalyticsError):
            await service.record(receipt.token, "article.view")
        assert (await service.record(receipt.token, "ad.impression")).recorded
        assert (await service.record(receipt.token, "ad.click")).recorded
        assert not (await service.record(receipt.token, "ad.click")).recorded
        other = await service.receipt(row.id, "fr", row.version)
        await service.record(other.token, "ad.impression")
        rows = await service.daily(
            reporting_actors.editor.principal, True, None, None, None, None, 20, 0
        )
        assert rows[0].impressions == 2 and rows[0].clicks == 1


async def test_receipt_unknown_wrong_language_stale_and_expired(auth_db, reporting_actors):
    row = await active_ad(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        service = AnalyticsService(auth)
        with pytest.raises(AnalyticsNotFound):
            await service.receipt(row.id, "ht", row.version)
        with pytest.raises(AnalyticsVersionConflict):
            await service.receipt(row.id, "fr", 1)
        with pytest.raises(AnalyticsError):
            await service.record("unjetoninvalide", "ad.impression")
        receipt = await service.receipt(row.id, "fr", row.version)
        auth.clock = lambda: receipt.expires_at
        with pytest.raises(AnalyticsError):
            await service.record(receipt.token, "ad.impression")
        assert await service.purge_expired() == 1
        assert (
            await auth_db.connection.scalar(select(func.count()).select_from(AnalyticsDailyCount))
            == 0
        )


async def test_stopped_ad_receipt_cannot_record(auth_db, reporting_actors):
    row = await active_ad(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        receipt = await AnalyticsService(auth).receipt(row.id, "fr", row.version)
        await AdvertisingService(auth).transition(
            reporting_actors.admin.principal, row.id, "pause", action(row.version)
        )
        with pytest.raises(AnalyticsVersionConflict):
            await AnalyticsService(auth).record(receipt.token, "ad.impression")


async def test_withdrawn_article_receipt_cannot_record(auth_db, reporting_actors):
    article = await released(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        service = AnalyticsService(auth)
        receipt = await service.receipt(article.id, "fr")
        with pytest.raises(AnalyticsError):
            await service.record(receipt.token, "ad.impression")
        await EditorialService(auth).withdraw(
            reporting_actors.super_admin.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Retrait"),
        )
        with pytest.raises(AnalyticsVersionConflict):
            await service.record(receipt.token, "article.view")
        with pytest.raises(AnalyticsNotFound):
            await service.receipt(article.id, "fr")


@pytest.mark.parametrize("role", ["reader", "reporter"])
async def test_statistics_and_audit_permissions(auth_db, reporting_actors, role):
    async with auth_db.service() as auth:
        principal = getattr(reporting_actors, role).principal
        with pytest.raises(PermissionDenied):
            await AnalyticsService(auth).overview(principal)
        with pytest.raises(PermissionDenied):
            await AuditService(auth).events(principal, None, None, None, None, None, 20, 0)


async def test_overview_audit_filters_and_privacy(auth_db, reporting_actors):
    row = await active_ad(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        overview = await AnalyticsService(auth).overview(reporting_actors.editor.principal)
        assert overview.users == {"active": 6} and overview.advertisements == {"active": 1}
        audit = AuditService(auth)
        with pytest.raises(PermissionDenied):
            await audit.events(
                reporting_actors.editor.principal, None, None, None, None, None, 20, 0
            )
        rows = await audit.events(
            reporting_actors.admin.principal, "advertising", row.id, None, None, None, 20, 0
        )
        assert {r.action for r in rows} == {"advertisement.created", "advertisement.activated"}
        assert all(
            set(r.model_dump())
            == {
                "event_id",
                "domain",
                "entity_type",
                "entity_id",
                "actor_id",
                "action",
                "version",
                "occurred_at",
            }
            for r in rows
        )
        filtered = await audit.events(
            reporting_actors.admin.principal,
            None,
            row.id,
            reporting_actors.admin.principal.user_id,
            None,
            None,
            20,
            0,
        )
        assert len(filtered) == 1
        assert (
            len(
                await audit.events(
                    reporting_actors.admin.principal, "identity", None, None, None, None, 20, 0
                )
            )
            == 6
        )
        assert (
            len(
                await audit.events(
                    reporting_actors.admin.principal, "advertising", row.id, None, None, None, 1, 1
                )
            )
            == 1
        )
        with pytest.raises(AnalyticsError):
            await audit.events(
                reporting_actors.admin.principal,
                None,
                None,
                None,
                auth.clock() - timedelta(days=32),
                None,
                20,
                0,
            )
        with pytest.raises(AnalyticsError):
            await AnalyticsService(auth).daily(
                reporting_actors.editor.principal,
                False,
                datetime(2026, 1, 1).date(),
                datetime(2026, 10, 1).date(),
                None,
                None,
                20,
                0,
            )


@pytest.mark.parametrize(
    "mutation",
    [
        "event_update",
        "event_delete",
        "ad_delete",
        "ad_version",
        "ad_active_content",
        "media_archive",
    ],
)
async def test_postgres_ad_history_and_content_guards(auth_db, reporting_actors, mutation):
    asset = await upload_image(auth_db, reporting_actors)
    row = await active_ad(auth_db, reporting_actors, media_id=asset.id, alt_text="Image")
    queries = {
        "event_update": update(AdvertisementEvent)
        .where(AdvertisementEvent.advertisement_id == row.id)
        .values(details={}),
        "event_delete": delete(AdvertisementEvent).where(
            AdvertisementEvent.advertisement_id == row.id
        ),
        "ad_delete": delete(Advertisement).where(Advertisement.id == row.id),
        "ad_version": update(Advertisement).where(Advertisement.id == row.id).values(version=7),
        "ad_active_content": update(Advertisement)
        .where(Advertisement.id == row.id)
        .values(headline="Corruption", version=3),
        "media_archive": update(MediaAsset)
        .where(MediaAsset.id == asset.id)
        .values(
            status="archived",
            version=2,
            archived_by=reporting_actors.admin.principal.user_id,
            archived_at=datetime.now(UTC),
        ),
    }
    with pytest.raises(DBAPIError):
        async with auth_db.connection.begin_nested():
            await auth_db.connection.execute(queries[mutation])


@pytest.mark.parametrize(
    "mutation",
    ["receipt_origin", "receipt_reset", "count_decrease", "count_delete", "count_origin"],
)
async def test_postgres_analytics_guards(auth_db, reporting_actors, mutation):
    article = await released(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        service = AnalyticsService(auth)
        receipt = await service.receipt(article.id, "fr")
        await service.record(receipt.token, "article.view")
    queries = {
        "receipt_origin": update(AnalyticsReceipt).values(language="ht"),
        "receipt_reset": update(AnalyticsReceipt).values(viewed=False),
        "count_decrease": update(AnalyticsDailyCount).values(count=0),
        "count_delete": delete(AnalyticsDailyCount),
        "count_origin": update(AnalyticsDailyCount).values(language="ht", count=2),
    }
    with pytest.raises(DBAPIError):
        async with auth_db.connection.begin_nested():
            await auth_db.connection.execute(queries[mutation])


async def test_operations_http_contract_and_no_cache(auth_db, reporting_actors):
    row = await active_ad(auth_db, reporting_actors)
    app = create_app()

    async def auth_dependency():
        async with auth_db.service() as auth:
            yield auth

    async def public_dependency():
        async with auth_db.service() as auth:
            yield PublicAdvertisingService(auth.session, auth)

    app.dependency_overrides[get_auth_service] = auth_dependency
    app.dependency_overrides[get_public_advertising_service] = public_dependency
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        public = await client.get("/api/v1/advertising/placements/homepage")
        assert public.status_code == 200 and public.headers["cache-control"] == "no-store"
        assert set(public.json()[0]) == {
            "id",
            "version",
            "advertiser_name",
            "label",
            "headline",
            "description",
            "destination_url",
            "language",
            "placement",
            "image",
        }
        assert (await client.get("/api/v1/advertising/campaigns")).status_code == 401
        assert (
            await client.get("/api/v1/audit/events", headers=reporting_actors.editor.headers)
        ).status_code == 403
        assert (
            await client.get("/api/v1/analytics/overview", headers=reporting_actors.editor.headers)
        ).status_code == 200
        response = await client.post(
            f"/api/v1/analytics/advertisements/{row.id}/receipt",
            json={"expected_version": row.version},
        )
        assert response.status_code == 201
        token = response.json()["token"]
        event = await client.post(
            "/api/v1/analytics/events", json={"token": token, "event": "ad.impression"}
        )
        assert event.json() == {"recorded": True}
        malformed = await client.post(
            "/api/v1/analytics/events", json={"token": "private-value", "event": "bad"}
        )
        assert malformed.status_code == 422 and "private-value" not in malformed.text


async def test_scheduled_ad_and_private_history(auth_db, reporting_actors):
    now = datetime.now(UTC)
    row = await active_ad(auth_db, reporting_actors, starts_at=now + timedelta(minutes=2))
    async with auth_db.service() as auth:
        public = PublicAdvertisingService(auth.session, auth)
        assert await public.placements("homepage", "fr", 3) == []
        auth.clock = lambda: row.starts_at
        assert (await public.placements("homepage", "fr", 3))[0].id == row.id
        service = AdvertisingService(auth)
        events = await service.events(reporting_actors.editor.principal, row.id, 10, 0)
        assert [e.version for e in events] == [2, 1]
        assert events[0].details["reason"] == "Decision documentee"
        assert (await service.get(reporting_actors.editor.principal, row.id)).id == row.id
        assert len(await service.list_campaigns(reporting_actors.editor.principal, 10, 0)) == 1


async def test_ad_permission_does_not_grant_private_media_access(auth_db, reporting_actors):
    asset = await upload_image(auth_db, reporting_actors, "editor")
    permission_id = await auth_db.connection.scalar(
        select(Permission.id).where(Permission.code == "advertising.write")
    )
    role_id = await auth_db.connection.scalar(select(Role.id).where(Role.code == "reporter"))
    await auth_db.connection.execute(
        RolePermission.__table__.insert().values(role_id=role_id, permission_id=permission_id)
    )
    async with auth_db.service() as auth:
        service = AdvertisingService(auth)
        with pytest.raises(PermissionDenied):
            await service.create(
                reporting_actors.reporter.principal, content(media_id=asset.id, alt_text="Image")
            )
    own = await upload_image(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        created = await AdvertisingService(auth).create(
            reporting_actors.reporter.principal, content(media_id=own.id, alt_text="Image")
        )
        assert created.media_id == own.id


async def test_purge_keeps_counts_and_valid_receipts(auth_db, reporting_actors):
    article = await released(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        service = AnalyticsService(auth)
        now = auth.clock()
        auth.clock = lambda: now - timedelta(minutes=20)
        old = await service.receipt(article.id, "fr")
        await service.record(old.token, "article.view")
        auth.clock = lambda: now
        valid = await service.receipt(article.id, "fr")
        assert await service.purge_expired() == 1
        assert await auth_db.connection.scalar(select(AnalyticsDailyCount.count)) == 1
        assert await auth_db.connection.scalar(select(AnalyticsReceipt.token_hash)) == token_hash(
            valid.token
        )


async def test_reopen_keeps_live_article_receipt_valid(auth_db, reporting_actors):
    article = await released(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        service = AnalyticsService(auth)
        receipt = await service.receipt(article.id, "fr")
        await EditorialService(auth).reopen(
            reporting_actors.editor.principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Correction"),
        )
        assert (await service.record(receipt.token, "article.view")).recorded


async def test_reactivated_ad_rejects_previous_receipt(auth_db, reporting_actors):
    row = await active_ad(auth_db, reporting_actors)
    async with auth_db.service() as auth:
        analytics = AnalyticsService(auth)
        receipt = await analytics.receipt(row.id, "fr", row.version)
        service = AdvertisingService(auth)
        row = await service.transition(
            reporting_actors.admin.principal, row.id, "pause", action(row.version)
        )
        row = await service.transition(
            reporting_actors.admin.principal, row.id, "activate", action(row.version)
        )
        with pytest.raises(AnalyticsVersionConflict):
            await analytics.record(receipt.token, "ad.impression")
        fresh = await analytics.receipt(row.id, "fr", row.version)
        assert (await analytics.record(fresh.token, "ad.impression")).recorded


async def test_operations_downgrade_preserves_data(auth_db, reporting_actors):
    from alembic import command
    from alembic.config import Config

    row = await ad(auth_db, reporting_actors)

    def downgrade(connection):
        config = Config("alembic.ini")
        config.attributes["connection"] = connection
        config.attributes["version_table_schema"] = connection.scalar(select(func.current_schema()))
        command.downgrade(config, "0009_newsletter")

    with pytest.raises(RuntimeError, match="must not be discarded"):
        async with auth_db.connection.begin_nested():
            await auth_db.connection.run_sync(downgrade)
    assert await auth_db.connection.scalar(select(Advertisement.id)) == row.id


async def test_receipt_rate_limit_http(auth_db, reporting_actors):
    row = await active_ad(auth_db, reporting_actors)
    app = create_app()

    async def auth_dependency():
        async with auth_db.service() as auth:
            yield auth

    app.dependency_overrides[get_auth_service] = auth_dependency
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        for _ in range(30):
            response = await client.post(
                f"/api/v1/analytics/advertisements/{row.id}/receipt",
                json={"expected_version": row.version},
            )
            assert response.status_code == 201
        denied = await client.post(
            f"/api/v1/analytics/advertisements/{row.id}/receipt",
            json={"expected_version": row.version},
        )
        assert denied.status_code == 429 and int(denied.headers["retry-after"]) > 0
