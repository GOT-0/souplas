import uuid
from datetime import datetime
from typing import Annotated, Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Language = Literal["fr", "ht", "en"]
CommentStatus = Literal["pending", "approved", "rejected", "hidden", "deleted"]
ReportStatus = Literal["open", "resolved", "dismissed"]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class PublicationLikeCount(BaseModel):
    count: int = Field(ge=0)


class PublicationLikeState(BaseModel):
    liked: bool


class CommunityInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class VersionInput(CommunityInput):
    expected_version: int = Field(ge=1)


class CommentCreate(CommunityInput):
    language: Language
    body: Body
    parent_id: uuid.UUID | None = None
    parent_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def parent_pair(self) -> Self:
        if (self.parent_id is None) != (self.parent_version is None):
            raise ValueError("La reponse exige l'identifiant et la version du commentaire parent.")
        return self


class GuestCommentCreate(CommentCreate):
    pseudonym: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)
    ]


class CommentUpdate(VersionInput):
    body: Body


class CommentDelete(VersionInput):
    reason: Reason | None = None


class CommentModeration(VersionInput):
    decision: Literal["approve", "reject", "hide", "delete"]
    reason: Reason | None = None

    @model_validator(mode="after")
    def decision_reason(self) -> Self:
        if self.decision != "approve" and self.reason is None:
            raise ValueError("Un motif est obligatoire pour refuser ou masquer un commentaire.")
        return self


class ReportCreate(VersionInput):
    category: Literal["spam", "abuse", "hate", "off_topic", "other"]
    reason: Reason


class ReportResolve(VersionInput):
    decision: Literal["resolve", "dismiss"]
    reason: Reason
    hide_comment: bool = False
    comment_expected_version: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def hide_version(self) -> Self:
        if self.hide_comment and (
            self.decision != "resolve" or self.comment_expected_version is None
        ):
            raise ValueError("Masquer exige une resolution et la version courante du commentaire.")
        if not self.hide_comment and self.comment_expected_version is not None:
            raise ValueError("La version du commentaire est reservee au masquage.")
        return self


class PublicComment(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    parent_id: uuid.UUID | None
    language: Language
    author_display_name: str
    body: str
    version: int
    created_at: datetime
    updated_at: datetime


class CommentResponse(PublicComment):
    publication_id: uuid.UUID
    source_revision: int
    parent_version: int | None
    author_id: uuid.UUID | None
    status: CommentStatus
    moderation_reason: str | None
    moderated_by: uuid.UUID | None
    moderated_at: datetime | None


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    comment_id: uuid.UUID
    comment_version: int
    reported_by: uuid.UUID | None
    category: str
    reason: str
    status: ReportStatus
    version: int
    resolved_by: uuid.UUID | None
    resolved_at: datetime | None
    resolution_reason: str | None
    created_at: datetime
    updated_at: datetime


class CommunityEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    version: int
    actor_id: uuid.UUID | None
    action: str
    details: dict[str, Any]
    occurred_at: datetime
