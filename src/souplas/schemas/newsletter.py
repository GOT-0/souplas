import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StrictBool,
    StringConstraints,
    model_validator,
)

from souplas.schemas.auth import TokenInput
from souplas.schemas.community import Language, Reason, VersionInput

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]
Subject = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200, pattern=r"^[^\r\n]+$"),
]


class SubscriptionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    email: EmailStr
    language: Language = "fr"
    consent: StrictBool

    @model_validator(mode="after")
    def require_consent(self) -> Self:
        if not self.consent:
            raise ValueError("Votre accord est necessaire pour recevoir la newsletter.")
        return self


class NewsletterTokenInput(TokenInput):
    pass


class CampaignContent(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    language: Language
    subject: Subject
    introduction: Text
    publication_ids: list[uuid.UUID] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def unique_articles(self) -> Self:
        if len(set(self.publication_ids)) != len(self.publication_ids):
            raise ValueError("Un article ne peut apparaitre qu'une fois dans la campagne.")
        return self


class CampaignUpdate(CampaignContent, VersionInput):
    pass


class CampaignCancel(VersionInput):
    reason: Reason


class NewsletterArticleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    publication_id: uuid.UUID
    source_revision: int
    position: int
    slug: str
    title: str
    excerpt: str


class CampaignResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    language: Language
    subject: str
    introduction: str
    status: Literal["draft", "queued", "cancelled"]
    version: int
    created_by: uuid.UUID
    queued_by: uuid.UUID | None
    queued_at: datetime | None
    recipient_count: int
    created_at: datetime
    updated_at: datetime
    articles: list[NewsletterArticleResponse] = []
    deliveries: dict[str, int] = {}


class SubscriberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    email: str
    language: Language
    status: Literal["pending", "active", "unsubscribed"]
    version: int
    requested_at: datetime
    confirmed_at: datetime | None
    unsubscribed_at: datetime | None


class NewsletterEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    version: int
    action: str
    details: dict[str, Any]
    occurred_at: datetime
