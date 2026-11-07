import uuid
from datetime import date, timedelta

from sqlalchemy import Date, case, cast, delete, func, select
from sqlalchemy.dialects.postgresql import insert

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
from souplas.models.analytics import AnalyticsDailyCount, AnalyticsReceipt
from souplas.models.community import Comment, CommentReport
from souplas.models.editorial import LiveTranslation, Publication
from souplas.models.identity import User
from souplas.models.newsletter import NewsletterDelivery, NewsletterSubscriber
from souplas.models.reporting import Report
from souplas.schemas.analytics import (
    AdvertisementStatistics,
    ArticleStatistics,
    OverviewResponse,
    ReceiptResponse,
    RecordEventResponse,
)


class AnalyticsService:
    def __init__(self, auth: AuthService) -> None:
        self.auth, self.session = auth, auth.session

    async def _publication(self, identifier: uuid.UUID, language: str) -> Publication:
        row = await self.session.scalar(
            select(Publication)
            .where(Publication.id == identifier)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if row is None or row.published_at is None or row.published_version is None:
            raise AnalyticsNotFound()
        live = await self.session.scalar(
            select(LiveTranslation.id).where(
                LiveTranslation.publication_id == identifier,
                LiveTranslation.version == row.published_version,
                LiveTranslation.language == language,
            )
        )
        if live is None:
            raise AnalyticsNotFound()
        return row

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
                version = article.published_version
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
                    version = article.published_version
                    flag, constraint = "viewed", "uq_analytics_daily_publication"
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
            end = end or await self._day()
            start = start or end - timedelta(days=29)
            if start > end or (end - start).days > 89:
                raise AnalyticsError()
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
