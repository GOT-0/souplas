import uuid
from datetime import date, timedelta
from typing import cast as type_cast

from sqlalchemy import Date, case, cast, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.sql.elements import ColumnElement

from souplas.domains.advertising.service import AdvertisingService, visible
from souplas.domains.analytics.errors import (
    AnalyticsError,
    AnalyticsNotFound,
    AnalyticsVersionConflict,
)
from souplas.domains.auth.security import new_token, token_hash
from souplas.domains.auth.service import AuthService, Principal
from souplas.domains.identity.rbac import PermissionCode as P
from souplas.models.advertising import Advertisement
from souplas.models.analytics import AnalyticsCoverage, AnalyticsDailyCount, AnalyticsReceipt
from souplas.models.community import Comment, CommentReport, GuestPublicationLike, PublicationLike
from souplas.models.editorial import LiveTranslation, Publication, PublicationTranslation
from souplas.models.identity import User
from souplas.models.newsletter import NewsletterDelivery, NewsletterSubscriber
from souplas.models.reporting import Report
from souplas.schemas.analytics import (
    AdvertisementStatistics,
    ArticleAudience,
    ArticleOption,
    ArticleStatistics,
    CountByName,
    DailyViews,
    OverviewResponse,
    PageReceiptInput,
    ReceiptResponse,
    RecordEventResponse,
    SiteAudience,
    TopArticle,
)


class AnalyticsService:
    def __init__(self, auth: AuthService) -> None:
        self.auth, self.session = auth, auth.session

    async def _publication(self, identifier: uuid.UUID, language: str) -> LiveTranslation:
        row = await self.session.scalar(
            select(Publication)
            .where(Publication.id == identifier)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if row is None or row.published_at is None:
            raise AnalyticsNotFound()
        live = await self.session.scalar(
            select(LiveTranslation).where(
                LiveTranslation.publication_id == identifier,
                LiveTranslation.language == language,
            )
        )
        if live is None:
            raise AnalyticsNotFound()
        return live

    async def _advertisement(self, identifier: uuid.UUID, language: str) -> Advertisement:
        row = await self.session.scalar(
            select(Advertisement)
            .where(
                Advertisement.id == identifier,
                Advertisement.language == language,
                *visible(self.auth.clock()),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if row is None:
            raise AnalyticsNotFound()
        return row

    async def receipt(
        self, identifier: uuid.UUID, language: str, expected_version: int | None = None
    ) -> ReceiptResponse:
        async with self.session.begin():
            if expected_version is None:
                article = await self._publication(identifier, language)
                version = article.version
                publication_id, advertisement_id = identifier, None
            else:
                ad = await self._advertisement(identifier, language)
                if ad.version != expected_version:
                    raise AnalyticsVersionConflict()
                version = ad.version
                publication_id, advertisement_id = None, identifier
            token = new_token()
            now = self.auth.clock()
            expires = now + timedelta(minutes=self.auth.settings.analytics_receipt_minutes)
            self.session.add(
                AnalyticsReceipt(
                    token_hash=token_hash(token),
                    publication_id=publication_id,
                    advertisement_id=advertisement_id,
                    source_version=version,
                    language=language,
                    created_at=now,
                    expires_at=expires,
                )
            )
            await self.session.flush()
            return ReceiptResponse(token=token, expires_at=expires)

    async def page_receipt(self, body: PageReceiptInput) -> ReceiptResponse:
        async with self.session.begin():
            token = new_token()
            now = self.auth.clock()
            expires = now + timedelta(minutes=self.auth.settings.analytics_receipt_minutes)
            self.session.add(
                AnalyticsReceipt(
                    token_hash=token_hash(token),
                    publication_id=None,
                    advertisement_id=None,
                    page_type=body.page_type,
                    page_key=body.page_key,
                    source_version=0,
                    language=body.language,
                    created_at=now,
                    expires_at=expires,
                )
            )
            await self.session.flush()
            return ReceiptResponse(token=token, expires_at=expires)

    async def _day(self) -> date:
        result = await self.session.scalar(
            select(cast(func.timezone("America/Port-au-Prince", self.auth.clock()), Date))
        )
        assert result is not None
        return result

    async def record(self, token: str, event: str) -> RecordEventResponse:
        async with self.session.begin():
            receipt = await self.session.scalar(
                select(AnalyticsReceipt).where(AnalyticsReceipt.token_hash == token_hash(token))
            )
            if receipt is None or receipt.expires_at <= self.auth.clock():
                raise AnalyticsError()
            try:
                if receipt.publication_id is not None:
                    if event != "article.view":
                        raise AnalyticsError()
                    article = await self._publication(receipt.publication_id, receipt.language)
                    version = article.version
                    flag, constraint = "viewed", "uq_analytics_daily_publication"
                elif receipt.page_type is not None:
                    if event != "page.view":
                        raise AnalyticsError()
                    version = 0
                    flag, constraint = "viewed", "uq_analytics_daily_page"
                else:
                    if (
                        event not in ("ad.impression", "ad.click")
                        or receipt.advertisement_id is None
                    ):
                        raise AnalyticsError()
                    ad = await self._advertisement(receipt.advertisement_id, receipt.language)
                    version = ad.version
                    flag, constraint = (
                        ("impressed" if event == "ad.impression" else "clicked"),
                        "uq_analytics_daily_advertisement",
                    )
            except AnalyticsNotFound as exc:
                raise AnalyticsVersionConflict() from exc
            receipt = await self.session.scalar(
                select(AnalyticsReceipt)
                .where(AnalyticsReceipt.id == receipt.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if receipt is None or receipt.expires_at <= self.auth.clock():
                raise AnalyticsError()
            if version != receipt.source_version:
                raise AnalyticsVersionConflict()
            if event == "ad.click" and not receipt.impressed:
                raise AnalyticsError()
            if getattr(receipt, flag):
                return RecordEventResponse(recorded=False)
            statement = insert(AnalyticsDailyCount).values(
                day=await self._day(),
                publication_id=receipt.publication_id,
                advertisement_id=receipt.advertisement_id,
                page_type=receipt.page_type,
                page_key=receipt.page_key,
                source_version=receipt.source_version,
                language=receipt.language,
                event=event,
                count=1,
            )
            await self.session.execute(
                statement.on_conflict_do_update(
                    constraint=constraint, set_={"count": AnalyticsDailyCount.count + 1}
                )
            )
            setattr(receipt, flag, True)
            return RecordEventResponse(recorded=True)

    async def _period(self, start: date | None, end: date | None) -> tuple[date, date]:
        end = end or await self._day()
        start = start or end - timedelta(days=29)
        if start > end or (end - start).days > 89:
            raise AnalyticsError()
        return start, end

    @staticmethod
    def _daily(rows: list[tuple[date, int]], start: date, end: date) -> list[DailyViews]:
        counts = dict(rows)
        return [
            DailyViews(
                day=start + timedelta(days=i), views=int(counts.get(start + timedelta(days=i), 0))
            )
            for i in range((end - start).days + 1)
        ]

    async def site_audience(
        self,
        principal: Principal,
        start: date | None,
        end: date | None,
        language: str | None,
    ) -> SiteAudience:
        async with AdvertisingService(self.auth)._transaction(principal, P.ANALYTICS_READ):
            start, end = await self._period(start, end)
            coverage = await self.session.scalar(
                select(
                    cast(
                        func.timezone("America/Port-au-Prince", AnalyticsCoverage.page_started_at),
                        Date,
                    )
                ).where(AnalyticsCoverage.id == 1)
            )
            assert coverage is not None
            base: list[ColumnElement[bool]] = [
                AnalyticsDailyCount.event.in_(["article.view", "page.view"])
            ]
            if language:
                base.append(AnalyticsDailyCount.language == language)
            period = [*base, AnalyticsDailyCount.day.between(start, end)]
            total_rows = await self.session.execute(
                select(AnalyticsDailyCount.event, func.sum(AnalyticsDailyCount.count))
                .where(*period)
                .group_by(AnalyticsDailyCount.event)
            )
            totals = {event: int(count) for event, count in total_rows}
            daily_rows = await self.session.execute(
                select(AnalyticsDailyCount.day, func.sum(AnalyticsDailyCount.count))
                .where(*period)
                .group_by(AnalyticsDailyCount.day)
            )
            language_rows = await self.session.execute(
                select(AnalyticsDailyCount.language, func.sum(AnalyticsDailyCount.count))
                .where(*period)
                .group_by(AnalyticsDailyCount.language)
            )
            type_rows = await self.session.execute(
                select(
                    case(
                        (AnalyticsDailyCount.event == "article.view", "article"),
                        else_=AnalyticsDailyCount.page_type,
                    ).label("kind"),
                    func.sum(AnalyticsDailyCount.count),
                )
                .where(*period)
                .group_by("kind")
            )
            top_rows = await self.session.execute(
                select(
                    AnalyticsDailyCount.publication_id,
                    func.sum(AnalyticsDailyCount.count).label("views"),
                )
                .where(*period, AnalyticsDailyCount.event == "article.view")
                .group_by(AnalyticsDailyCount.publication_id)
                .order_by(
                    func.sum(AnalyticsDailyCount.count).desc(), AnalyticsDailyCount.publication_id
                )
                .limit(10)
            )
            top = [
                (identifier, int(views)) for identifier, views in top_rows if identifier is not None
            ]
            titles: dict[uuid.UUID, str] = {}
            if top:
                title_rows = await self.session.execute(
                    select(
                        PublicationTranslation.publication_id,
                        PublicationTranslation.language,
                        PublicationTranslation.title,
                    ).where(PublicationTranslation.publication_id.in_([item[0] for item in top]))
                )
                for identifier, title_language, title in title_rows:
                    if identifier not in titles or title_language == (language or "fr"):
                        titles[identifier] = title
            days = (end - start).days + 1
            previous_start = start - timedelta(days=days)
            previous_total: int | None = None
            if previous_start > coverage:
                previous_total = int(
                    await self.session.scalar(
                        select(func.coalesce(func.sum(AnalyticsDailyCount.count), 0)).where(
                            *base,
                            AnalyticsDailyCount.day.between(
                                previous_start, start - timedelta(days=1)
                            ),
                        )
                    )
                    or 0
                )
            article_views = totals.get("article.view", 0)
            other_views = totals.get("page.view", 0)
            return SiteAudience(
                start=start,
                end=end,
                page_measurement_started=coverage,
                page_coverage_complete=start > coverage,
                total_views=article_views + other_views,
                article_views=article_views,
                other_page_views=other_views,
                previous_total_views=previous_total,
                daily=self._daily([(day, int(value)) for day, value in daily_rows], start, end),
                by_language=[
                    CountByName(name=name, views=int(value)) for name, value in language_rows
                ],
                by_page_type=[
                    CountByName(name=str(name), views=int(type_cast(int, value)))
                    for name, value in type_rows
                ],
                top_articles=[
                    TopArticle(
                        publication_id=identifier,
                        title=titles.get(identifier, str(identifier)),
                        views=views,
                    )
                    for identifier, views in top
                ],
            )

    async def article_audience(
        self,
        principal: Principal,
        identifier: uuid.UUID,
        start: date | None,
        end: date | None,
        language: str | None,
    ) -> ArticleAudience:
        async with AdvertisingService(self.auth)._transaction(principal, P.ANALYTICS_READ):
            start, end = await self._period(start, end)
            article = await self.session.scalar(
                select(Publication.id).where(Publication.id == identifier)
            )
            if article is None:
                raise AnalyticsNotFound()
            title = await self.session.scalar(
                select(PublicationTranslation.title).where(
                    PublicationTranslation.publication_id == identifier,
                    PublicationTranslation.language == (language or "fr"),
                )
            )
            if title is None:
                title = await self.session.scalar(
                    select(PublicationTranslation.title)
                    .where(PublicationTranslation.publication_id == identifier)
                    .limit(1)
                )
            period = [
                AnalyticsDailyCount.publication_id == identifier,
                AnalyticsDailyCount.event == "article.view",
                AnalyticsDailyCount.day.between(start, end),
            ]
            if language:
                period.append(AnalyticsDailyCount.language == language)
            daily_rows = await self.session.execute(
                select(AnalyticsDailyCount.day, func.sum(AnalyticsDailyCount.count))
                .where(*period)
                .group_by(AnalyticsDailyCount.day)
            )
            language_rows = await self.session.execute(
                select(AnalyticsDailyCount.language, func.sum(AnalyticsDailyCount.count))
                .where(*period)
                .group_by(AnalyticsDailyCount.language)
            )
            version_rows = await self.session.execute(
                select(AnalyticsDailyCount.source_version, func.sum(AnalyticsDailyCount.count))
                .where(*period)
                .group_by(AnalyticsDailyCount.source_version)
            )
            likes = int(
                await self.session.scalar(
                    select(func.count())
                    .select_from(PublicationLike)
                    .where(
                        PublicationLike.publication_id == identifier,
                        PublicationLike.active.is_(True),
                    )
                )
                or 0
            )
            likes += int(
                await self.session.scalar(
                    select(func.count())
                    .select_from(GuestPublicationLike)
                    .where(
                        GuestPublicationLike.publication_id == identifier,
                        GuestPublicationLike.active.is_(True),
                    )
                )
                or 0
            )
            comments = int(
                await self.session.scalar(
                    select(func.count())
                    .select_from(Comment)
                    .where(
                        Comment.publication_id == identifier,
                        Comment.status == "approved",
                        *([Comment.language == language] if language else []),
                    )
                )
                or 0
            )
            daily = self._daily([(day, int(value)) for day, value in daily_rows], start, end)
            return ArticleAudience(
                publication_id=identifier,
                title=title or str(identifier),
                start=start,
                end=end,
                total_views=sum(item.views for item in daily),
                daily=daily,
                by_language=[
                    CountByName(name=name, views=int(value)) for name, value in language_rows
                ],
                by_version=[
                    CountByName(name=str(name), views=int(value)) for name, value in version_rows
                ],
                active_likes=likes,
                public_comments=comments,
            )

    async def search_articles(self, principal: Principal, query: str) -> list[ArticleOption]:
        async with AdvertisingService(self.auth)._transaction(principal, P.ANALYTICS_READ):
            if not query.strip():
                return []
            rows = await self.session.execute(
                select(PublicationTranslation.publication_id, PublicationTranslation.title)
                .where(PublicationTranslation.title.contains(query.strip(), autoescape=True))
                .order_by(PublicationTranslation.title)
                .limit(40)
            )
            seen: set[uuid.UUID] = set()
            result: list[ArticleOption] = []
            for identifier, title in rows:
                if identifier not in seen:
                    seen.add(identifier)
                    result.append(ArticleOption(publication_id=identifier, title=title))
                if len(result) == 10:
                    break
            return result

    async def purge_expired(self) -> int:
        async with self.session.begin():
            expired = (
                delete(AnalyticsReceipt)
                .where(AnalyticsReceipt.expires_at <= self.auth.clock())
                .returning(AnalyticsReceipt.id)
                .cte("expired_receipts")
            )
            return int(await self.session.scalar(select(func.count()).select_from(expired)) or 0)

    async def overview(self, principal: Principal) -> OverviewResponse:
        async with AdvertisingService(self.auth)._transaction(principal, P.ANALYTICS_READ):
            output: dict[str, dict[str, int]] = {}
            for field, table, column in (
                ("users", User, User.status),
                ("reports", Report, Report.status),
                ("publications", Publication, Publication.status),
                ("live_languages", LiveTranslation, LiveTranslation.language),
                ("comments", Comment, Comment.status),
                ("community_reports", CommentReport, CommentReport.status),
                ("subscribers", NewsletterSubscriber, NewsletterSubscriber.status),
                ("newsletter_deliveries", NewsletterDelivery, NewsletterDelivery.status),
                ("advertisements", Advertisement, Advertisement.status),
            ):
                rows = await self.session.execute(
                    select(column, func.count()).select_from(table).group_by(column)
                )
                output[field] = {str(key): int(count) for key, count in rows}
            return OverviewResponse(**output)

    async def daily(
        self,
        principal: Principal,
        advertisements: bool,
        start: date | None,
        end: date | None,
        language: str | None,
        identifier: uuid.UUID | None,
        limit: int,
        offset: int,
    ) -> list[ArticleStatistics] | list[AdvertisementStatistics]:
        async with AdvertisingService(self.auth)._transaction(principal, P.ANALYTICS_READ):
            start, end = await self._period(start, end)
            target = (
                AnalyticsDailyCount.advertisement_id
                if advertisements
                else AnalyticsDailyCount.publication_id
            )
            columns = [
                AnalyticsDailyCount.day,
                target,
                AnalyticsDailyCount.language,
                AnalyticsDailyCount.source_version,
            ]
            query = select(
                *columns,
                func.sum(
                    case(
                        (
                            AnalyticsDailyCount.event
                            == ("ad.impression" if advertisements else "article.view"),
                            AnalyticsDailyCount.count,
                        ),
                        else_=0,
                    )
                ).label("views"),
                func.sum(
                    case(
                        (AnalyticsDailyCount.event == "ad.click", AnalyticsDailyCount.count),
                        else_=0,
                    )
                ).label("clicks"),
            ).where(target.is_not(None), AnalyticsDailyCount.day.between(start, end))
            if language:
                query = query.where(AnalyticsDailyCount.language == language)
            if identifier:
                query = query.where(target == identifier)
            rows = await self.session.execute(
                query.group_by(*columns)
                .order_by(
                    AnalyticsDailyCount.day.desc(),
                    target,
                    AnalyticsDailyCount.source_version,
                    AnalyticsDailyCount.language,
                )
                .limit(limit)
                .offset(offset)
            )
            if advertisements:
                return [
                    AdvertisementStatistics(
                        day=d,
                        advertisement_id=i,
                        language=lang,
                        source_version=v,
                        impressions=int(views),
                        clicks=int(clicks),
                    )
                    for d, i, lang, v, views, clicks in (tuple(row) for row in rows)
                ]
            return [
                ArticleStatistics(
                    day=d, publication_id=i, language=lang, source_version=v, views=int(views)
                )
                for d, i, lang, v, views, _ in (tuple(row) for row in rows)
            ]
