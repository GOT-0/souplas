import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from souplas.schemas.auth import AuthInput, TokenInput
from souplas.schemas.community import Language

AnalyticsEvent = Literal["article.view", "page.view", "ad.impression", "ad.click"]
PageType = Literal[
    "home", "articles", "rubric", "scope", "theme", "theme_section", "institutional", "comments"
]

PAGE_KEYS: dict[str, set[str]] = {
    "home": {"home"},
    "articles": {"articles"},
    "comments": {"comments"},
    "scope": {"regional", "national", "international"},
    "theme": {"regions", "haiti", "grands-enjeux"},
    "theme_section": {
        "regions/vie-locale",
        "regions/economie",
        "regions/societe",
        "regions/culture",
        "regions/sport",
        "regions/institutions",
        "haiti/politique",
        "haiti/economie",
        "haiti/societe",
        "haiti/faits-marquants",
        "grands-enjeux/environnement",
        "grands-enjeux/sante",
        "grands-enjeux/education",
        "grands-enjeux/initiatives-citoyennes",
    },
    "rubric": {
        "editorial",
        "economie",
        "sport",
        "societe",
        "culture",
        "politique",
        "geopolitique",
        "education",
        "sante",
        "environnement",
        "technologie-numerique",
        "justice-securite",
        "sciences-recherche",
        "faits-marquants",
    },
    "institutional": {"a-propos", "contact", "mentions-legales", "confidentialite"},
}


class ArticleReceiptInput(AuthInput):
    language: Language = "fr"


class AdvertisementReceiptInput(ArticleReceiptInput):
    expected_version: int = Field(ge=1)


class PageReceiptInput(ArticleReceiptInput):
    page_type: PageType
    page_key: str = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def valid_page(self) -> "PageReceiptInput":
        if self.page_key not in PAGE_KEYS[self.page_type]:
            raise ValueError("Page publique inconnue")
        return self


class ReceiptResponse(BaseModel):
    token: str = Field(repr=False)
    expires_at: datetime


class RecordEventInput(TokenInput):
    event: AnalyticsEvent


class RecordEventResponse(BaseModel):
    recorded: bool


class ArticleStatistics(BaseModel):
    day: date
    publication_id: uuid.UUID
    language: Language
    source_version: int
    views: int


class AdvertisementStatistics(BaseModel):
    day: date
    advertisement_id: uuid.UUID
    language: Language
    source_version: int
    impressions: int
    clicks: int


class DailyViews(BaseModel):
    day: date
    views: int


class CountByName(BaseModel):
    name: str
    views: int


class TopArticle(BaseModel):
    publication_id: uuid.UUID
    title: str
    views: int


class ArticleOption(BaseModel):
    publication_id: uuid.UUID
    title: str


class SiteAudience(BaseModel):
    start: date
    end: date
    page_measurement_started: date
    page_coverage_complete: bool
    total_views: int
    article_views: int
    other_page_views: int
    previous_total_views: int | None
    daily: list[DailyViews]
    by_language: list[CountByName]
    by_page_type: list[CountByName]
    top_articles: list[TopArticle]


class ArticleAudience(BaseModel):
    publication_id: uuid.UUID
    title: str
    start: date
    end: date
    total_views: int
    daily: list[DailyViews]
    by_language: list[CountByName]
    by_version: list[CountByName]
    active_likes: int
    public_comments: int


class OverviewResponse(BaseModel):
    users: dict[str, int]
    reports: dict[str, int]
    publications: dict[str, int]
    live_languages: dict[str, int]
    comments: dict[str, int]
    community_reports: dict[str, int]
    subscribers: dict[str, int]
    newsletter_deliveries: dict[str, int]
    advertisements: dict[str, int]


AuditDomain = Literal[
    "identity",
    "auth",
    "reporting",
    "editorial",
    "media",
    "community",
    "newsletter",
    "advertising",
    "contact",
]


class AuditResponse(BaseModel):
    event_id: uuid.UUID
    domain: AuditDomain
    entity_type: str
    entity_id: uuid.UUID | None
    actor_id: uuid.UUID | None
    action: str
    version: int | None
    occurred_at: datetime
