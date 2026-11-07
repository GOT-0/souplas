import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from souplas.schemas.media import AttachedMedia, PublicMedia

Language = Literal["fr", "ht", "en"]
PublicationStatus = Literal[
    "draft", "submitted", "changes_requested", "approved", "published", "withdrawn"
]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Excerpt = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100000)]
Slug = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=160, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$"
    ),
]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class EditorialInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class TranslationContent(EditorialInput):
    slug: Slug
    title: Title
    excerpt: Excerpt
    body: Body


class PublicationCreate(TranslationContent):
    source_report_id: uuid.UUID
    language: Language


class VersionInput(EditorialInput):
    expected_version: int = Field(ge=1)


class TranslationCreate(TranslationContent, VersionInput):
    language: Language
    reason: Reason | None = None


class TranslationUpdate(TranslationContent, VersionInput):
    reason: Reason | None = None


class PublicationRestore(VersionInput):
    revision_version: int = Field(ge=1)
    reason: Reason


class PublicationReview(VersionInput):
    decision: Literal["approve", "request_changes"]
    reason: Reason | None = None


class PublicationAction(VersionInput):
    reason: Reason


class EditorialResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class TranslationResponse(EditorialResponse):
    language: Language
    slug: str
    title: str
    excerpt: str
    body: str
    created_by: uuid.UUID
    updated_by: uuid.UUID
    created_at: datetime
    updated_at: datetime


class PublicationSummary(EditorialResponse):
    id: uuid.UUID
    title: str
    source_report_id: uuid.UUID
    source_report_version: int
    created_by: uuid.UUID
    original_language: Language
    status: PublicationStatus
    version: int
    created_at: datetime
    updated_at: datetime
    languages: list[Language]
    submitted_by: uuid.UUID | None = None
    approved_by: uuid.UUID | None = None
    published_version: int | None = None
    published_at: datetime | None = None


class PublicationResponse(PublicationSummary):
    translations: list[TranslationResponse]
    media: list[AttachedMedia] = Field(default_factory=list)


class RevisionResponse(EditorialResponse):
    version: int
    actor_id: uuid.UUID
    created_at: datetime
    snapshot: dict[str, Any]


class EventResponse(EditorialResponse):
    version: int
    actor_id: uuid.UUID
    action: str
    details: dict[str, Any]
    occurred_at: datetime


class PublicPublicationSummary(BaseModel):
    id: uuid.UUID
    language: Language
    slug: str
    title: str
    excerpt: str
    published_at: datetime


class PublicPublicationResponse(PublicPublicationSummary):
    body: str
    media: list[PublicMedia] = Field(default_factory=list)
