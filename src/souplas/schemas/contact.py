import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints

Language = Literal["fr", "ht", "en"]
ContactStatus = Literal["new", "processed"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class ContactSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    request_id: uuid.UUID
    language: Language
    name: ShortText
    email: EmailStr = Field(max_length=320)
    subject: ShortText
    message: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=10, max_length=10000)
    ]
    publication_id: uuid.UUID | None = None
    website: Literal[""] = ""


class ContactReceipt(BaseModel):
    reference: uuid.UUID


class ContactSummary(BaseModel):
    id: uuid.UUID
    language: Language
    name: str
    subject: str
    publication_id: uuid.UUID | None
    article_title: str | None
    article_slug: str | None
    article_version: int | None
    status: ContactStatus
    version: int
    created_at: datetime
    processed_at: datetime | None
    processed_by: uuid.UUID | None


class ContactEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    actor_id: uuid.UUID | None
    version: int
    action: str
    occurred_at: datetime


class ContactDetail(ContactSummary):
    email: str
    message: str
    events: list[ContactEventResponse]


class ContactPage(BaseModel):
    items: list[ContactSummary]
    total: int
    limit: int
    offset: int


class ContactTransition(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    expected_version: int = Field(ge=1)
    status: ContactStatus
