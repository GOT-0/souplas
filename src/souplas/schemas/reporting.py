import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, StringConstraints

from souplas.models.reporting import ProposalStatus, ReportStatus

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Summary = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10000)]
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100000)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class ReportingInput(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class ProposalInput(ReportingInput):
    title: Title
    summary: Summary
    location: Title | None = None


class VersionInput(ReportingInput):
    expected_version: int = Field(ge=1)


class ProposalUpdate(ProposalInput, VersionInput):
    pass


class AssignmentInput(VersionInput):
    reporter_id: uuid.UUID
    due_at: AwareDatetime | None = None


class ProposalDecision(VersionInput):
    decision: Literal["accept", "reject"]
    reporter_id: uuid.UUID | None = None
    due_at: AwareDatetime | None = None
    reason: Note | None = None


class SourceInput(ReportingInput):
    label: Title
    url: HttpUrl | None = Field(default=None, max_length=2000)
    notes: Note | None = None


class ReportInput(ReportingInput):
    title: Title
    body: Body
    language: Literal["fr", "ht", "en"] = "fr"
    sources: list[SourceInput] = Field(default_factory=list, max_length=50)


class ReportCreate(ReportInput):
    proposal_id: uuid.UUID


class ReportUpdate(ReportInput, VersionInput):
    pass


class ReportReview(VersionInput):
    decision: Literal["accept", "request_changes"]
    reason: Note | None = None


class ReportingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ProposalResponse(ReportingResponse):
    id: uuid.UUID
    author_id: uuid.UUID
    title: str
    summary: str
    location: str | None
    status: ProposalStatus
    version: int
    created_at: datetime
    updated_at: datetime


class ReporterResponse(ReportingResponse):
    user_id: uuid.UUID
    display_name: str


class AssignmentResponse(ReportingResponse):
    id: uuid.UUID
    proposal_id: uuid.UUID
    reporter_id: uuid.UUID
    assigned_by: uuid.UUID
    assigned_at: datetime
    due_at: datetime | None
    revoked_at: datetime | None
    revoked_by: uuid.UUID | None


class SourceResponse(ReportingResponse):
    label: str
    url: str | None
    notes: str | None


class ReportSummary(ReportingResponse):
    id: uuid.UUID
    proposal_id: uuid.UUID
    created_by: uuid.UUID
    title: str
    language: str
    status: ReportStatus
    version: int
    created_at: datetime
    updated_at: datetime


class ReportResponse(ReportSummary):
    body: str
    sources: list[SourceResponse]


class RevisionResponse(ReportingResponse):
    version: int
    actor_id: uuid.UUID
    snapshot: dict[str, Any]
    created_at: datetime


class EventResponse(ReportingResponse):
    id: uuid.UUID
    actor_id: uuid.UUID
    action: str
    details: dict[str, Any]
    occurred_at: datetime
