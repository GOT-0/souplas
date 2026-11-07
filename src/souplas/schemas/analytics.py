import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field

from souplas.schemas.auth import AuthInput, TokenInput
from souplas.schemas.community import Language

AnalyticsEvent = Literal["article.view", "ad.impression", "ad.click"]


class ArticleReceiptInput(AuthInput):
    language: Language = "fr"


class AdvertisementReceiptInput(ArticleReceiptInput):
    expected_version: int = Field(ge=1)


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
    "identity", "auth", "reporting", "editorial", "media", "community", "newsletter", "advertising"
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
