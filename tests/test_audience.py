"""Public page measurement and private audience summaries."""

import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import func, select, update

from souplas.api.dependencies import get_auth_service
from souplas.domains.analytics.errors import (
    AnalyticsError,
    AnalyticsNotFound,
    AnalyticsVersionConflict,
)
from souplas.domains.analytics.service import AnalyticsService
from souplas.domains.editorial.service import EditorialService
from souplas.domains.identity.rbac import PermissionDenied
from souplas.main import create_app
from souplas.models.analytics import AnalyticsCoverage, AnalyticsDailyCount, AnalyticsReceipt
from souplas.schemas.analytics import PageReceiptInput
from souplas.schemas.editorial import PublicationAction
from test_editorial_workflow import released


def test_page_categories_are_bounded() -> None:
    assert PageReceiptInput(page_type="theme_section", page_key="haiti/politique").page_key
    for values in (
        {"page_type": "theme_section", "page_key": "haiti/unknown"},
        {"page_type": "home", "page_key": "?q=private"},
        {"page_type": "account", "page_key": "home"},
    ):
        with pytest.raises(ValidationError):
            PageReceiptInput(**values)


async def test_site_and_article_audience_and_receipt_dedup(auth_db, reporting_actors) -> None:
    article = await released(auth_db, reporting_actors)
    principal = reporting_actors.editor.principal
    async with auth_db.service() as auth:
        service = AnalyticsService(auth)
        home = await service.page_receipt(PageReceiptInput(page_type="home", page_key="home"))
        article_receipt = await service.receipt(article.id, "fr")
        assert (await service.record(home.token, "page.view")).recorded
        assert not (await service.record(home.token, "page.view")).recorded
        assert (await service.record(article_receipt.token, "article.view")).recorded
        with pytest.raises(AnalyticsError):
            await service.record(home.token, "article.view")
        site = await service.site_audience(principal, None, None, None)
        detail = await service.article_audience(principal, article.id, None, None, None)
        assert (site.total_views, site.article_views, site.other_page_views) == (2, 1, 1)
        assert sum(day.views for day in site.daily) == 2
        assert site.by_page_type and {row.name: row.views for row in site.by_page_type} == {
            "article": 1,
            "home": 1,
        }
        assert detail.total_views == 1 and sum(day.views for day in detail.daily) == 1
        assert detail.by_version[0].name == str(article.published_version)
        assert detail.active_likes == detail.public_comments == 0
        assert site.page_measurement_started <= site.end
        with pytest.raises(PermissionDenied):
            await service.site_audience(reporting_actors.reader.principal, None, None, None)
        assert (
            await auth_db.connection.scalar(select(func.count()).select_from(AnalyticsReceipt)) == 2
        )
        assert await auth_db.connection.scalar(select(func.sum(AnalyticsDailyCount.count))) == 2


async def test_audience_retains_archived_article_and_partial_coverage(
    auth_db, reporting_actors
) -> None:
    article = await released(auth_db, reporting_actors)
    principal = reporting_actors.super_admin.principal
    async with auth_db.service() as auth:
        service = AnalyticsService(auth)
        receipt = await service.receipt(article.id, "fr")
        unused_receipt = await service.receipt(article.id, "fr")
        await service.record(receipt.token, "article.view")
        await EditorialService(auth).withdraw(
            principal,
            article.id,
            PublicationAction(expected_version=article.version, reason="Archivage motivé"),
        )
        with pytest.raises(AnalyticsNotFound):
            await service.receipt(article.id, "fr")
        with pytest.raises(AnalyticsVersionConflict):
            await service.record(unused_receipt.token, "article.view")
        detail = await service.article_audience(principal, article.id, None, None, None)
        assert detail.total_views == 1
        matches = await service.search_articles(principal, detail.title[:8])
        assert any(item.publication_id == article.id for item in matches)
        old = await service.site_audience(
            principal, detail.start - timedelta(days=30), detail.start - timedelta(days=1), None
        )
        assert not old.page_coverage_complete and old.previous_total_views is None


async def test_audience_http_permissions_and_page_input(auth_db, reporting_actors) -> None:
    app = create_app()

    async def auth_dependency():
        async with auth_db.service() as auth:
            yield auth

    app.dependency_overrides[get_auth_service] = auth_dependency
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        invalid = await client.post(
            "/api/v1/analytics/pages/receipt",
            json={"page_type": "institutional", "page_key": "unknown"},
        )
        assert invalid.status_code == 422
        issued = await client.post(
            "/api/v1/analytics/pages/receipt",
            json={"page_type": "institutional", "page_key": "contact"},
        )
        assert issued.status_code == 201
        token = issued.json()["token"]
        assert (
            await client.post(
                "/api/v1/analytics/events", json={"token": token, "event": "page.view"}
            )
        ).json() == {"recorded": True}
        assert (
            await client.get(
                "/api/v1/analytics/audience/site", headers=reporting_actors.reader.headers
            )
        ).status_code == 403
        result = await client.get(
            "/api/v1/analytics/audience/site", headers=reporting_actors.editor.headers
        )
        assert result.status_code == 200 and result.json()["other_page_views"] == 1
        missing = await client.get(
            f"/api/v1/analytics/audience/publications/{uuid.uuid4()}",
            headers=reporting_actors.editor.headers,
        )
        assert missing.status_code == 404


async def test_site_comparison_uses_covered_days_and_fills_zero_days(
    auth_db, reporting_actors
) -> None:
    async with auth_db.service() as auth:
        today = await AnalyticsService(auth)._day()
    await auth_db.connection.execute(
        update(AnalyticsCoverage).where(AnalyticsCoverage.id == 1).values(
            page_started_at=datetime.now(UTC) - timedelta(days=10)
        )
    )
    for day, count in ((today - timedelta(days=2), 4), (today - timedelta(days=5), 3)):
        await auth_db.connection.execute(AnalyticsDailyCount.__table__.insert().values(
            day=day, page_type="home", page_key="home", source_version=0,
            language="fr", event="page.view", count=count,
        ))
    async with auth_db.service() as auth:
        result = await AnalyticsService(auth).site_audience(
            reporting_actors.editor.principal, today - timedelta(days=2), today, None
        )
    assert result.page_coverage_complete
    assert result.total_views == 4 and result.previous_total_views == 3
    assert [item.views for item in result.daily] == [4, 0, 0]
