import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from souplas.db.base import Base, TimestampMixin


class ProposalStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class ReportStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    CHANGES_REQUESTED = "changes_requested"
    ACCEPTED = "accepted"


class Proposal(TimestampMixin, Base):
    __tablename__ = "reporting_proposals"
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text())
    location: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), server_default="draft", default="draft")
    version: Mapped[int] = mapped_column(server_default="1", default=1)

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'submitted', 'accepted', 'rejected')", name="status"),
        CheckConstraint("version > 0", name="version_positive"),
        Index("ix_reporting_proposals_author_created", "author_id", "created_at", "id"),
        Index("ix_reporting_proposals_status_created", "status", "created_at", "id"),
    )


class ReportingAssignment(Base):
    __tablename__ = "reporting_assignments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reporting_proposals.id", ondelete="RESTRICT")
    )
    reporter_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    assigned_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )

    __table_args__ = (
        Index(
            "uq_reporting_assignments_active",
            "proposal_id",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
        Index("ix_reporting_assignments_reporter_id", "reporter_id"),
        Index("ix_reporting_assignments_assigned_by", "assigned_by"),
        Index("ix_reporting_assignments_revoked_by", "revoked_by"),
        CheckConstraint("(revoked_at IS NULL) = (revoked_by IS NULL)", name="revocation_pair"),
    )


class Report(TimestampMixin, Base):
    __tablename__ = "reporting_reports"
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reporting_proposals.id", ondelete="RESTRICT"), unique=True
    )
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text())
    language: Mapped[str] = mapped_column(String(5))
    status: Mapped[str] = mapped_column(String(20), server_default="draft", default="draft")
    version: Mapped[int] = mapped_column(server_default="1", default=1)

    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'submitted', 'changes_requested', 'accepted')", name="status"
        ),
        CheckConstraint("language IN ('fr', 'ht', 'en')", name="language"),
        CheckConstraint("version > 0", name="version_positive"),
        Index("ix_reporting_reports_created_by", "created_by"),
        Index("ix_reporting_reports_status_created", "status", "created_at", "id"),
    )


class ReportSource(Base):
    __tablename__ = "reporting_sources"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reporting_reports.id", ondelete="RESTRICT")
    )
    position: Mapped[int] = mapped_column()
    label: Mapped[str] = mapped_column(String(200))
    url: Mapped[str | None] = mapped_column(Text())
    notes: Mapped[str | None] = mapped_column(Text())

    __table_args__ = (
        Index("uq_reporting_sources_position", "report_id", "position", unique=True),
        CheckConstraint("position >= 0", name="position_nonnegative"),
    )


class ReportRevision(Base):
    __tablename__ = "reporting_revisions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reporting_reports.id", ondelete="RESTRICT")
    )
    version: Mapped[int] = mapped_column()
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )

    __table_args__ = (
        Index("uq_reporting_revisions_version", "report_id", "version", unique=True),
        Index("ix_reporting_revisions_actor_id", "actor_id"),
        CheckConstraint("version > 0", name="version_positive"),
    )


class ReportingEvent(Base):
    __tablename__ = "reporting_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    proposal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reporting_proposals.id", ondelete="RESTRICT")
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    action: Mapped[str] = mapped_column(String(50))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB(), default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )

    __table_args__ = (
        Index("ix_reporting_events_proposal_time", "proposal_id", "occurred_at", "id"),
        Index("ix_reporting_events_actor_id", "actor_id"),
    )
