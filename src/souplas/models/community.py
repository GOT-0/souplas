import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from souplas.db.base import Base, TimestampMixin


class Comment(TimestampMixin, Base):
    __tablename__ = "community_comments"
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publication_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("editorial_publications.id", ondelete="RESTRICT")
    )
    source_revision: Mapped[int] = mapped_column()
    language: Mapped[str] = mapped_column(String(5))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    parent_version: Mapped[int | None] = mapped_column()
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    author_display_name: Mapped[str] = mapped_column(String(100))
    body: Mapped[str] = mapped_column(Text())
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    moderation_reason: Mapped[str | None] = mapped_column(Text())
    moderated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    moderated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        ForeignKeyConstraint(
            ["publication_id", "source_revision"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["publication_id", "language", "parent_id"],
            [
                "community_comments.publication_id",
                "community_comments.language",
                "community_comments.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["parent_id", "parent_version"],
            ["community_comment_events.comment_id", "community_comment_events.version"],
            name="fk_community_comments_parent_revision",
            use_alter=True,
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "publication_id", "language", "id", name="uq_community_comments_parent_scope"
        ),
        CheckConstraint("language IN ('fr', 'ht', 'en')", name="language"),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'hidden', 'deleted')", name="status"
        ),
        CheckConstraint("version > 0 AND source_revision > 0", name="version_positive"),
        CheckConstraint("length(trim(body)) BETWEEN 1 AND 5000", name="body_length"),
        CheckConstraint(
            "(parent_id IS NULL) = (parent_version IS NULL) "
            "AND (parent_id IS NULL OR (parent_id <> id AND parent_version > 0))",
            name="parent_pair",
        ),
        CheckConstraint(
            "(moderated_by IS NULL) = (moderated_at IS NULL) "
            "AND (status NOT IN ('approved','rejected','hidden') OR moderated_by IS NOT NULL)",
            name="moderation_pair",
        ),
        CheckConstraint(
            "moderated_by IS NULL OR moderated_by <> author_id", name="independent_moderation"
        ),
        CheckConstraint(
            "status <> 'pending' OR (moderated_by IS NULL AND moderation_reason IS NULL)",
            name="pending_review",
        ),
        Index("ix_community_comments_author", "author_id", "created_at", "id"),
        Index("ix_community_comments_moderator", "moderated_by"),
        Index("ix_community_comments_parent", "parent_id", "parent_version"),
        Index("ix_community_comments_publication_revision", "publication_id", "source_revision"),
        Index(
            "ix_community_comments_public",
            "publication_id",
            "language",
            "parent_id",
            "created_at",
            "id",
            postgresql_where=text("status = 'approved'"),
        ),
        Index("ix_community_comments_queue", "status", "created_at", "id"),
    )


class CommentEvent(Base):
    __tablename__ = "community_comment_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    comment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("community_comments.id", ondelete="RESTRICT")
    )
    version: Mapped[int] = mapped_column()
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    action: Mapped[str] = mapped_column(String(40))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB())
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("comment_id", "version", name="uq_community_comment_events_version"),
        CheckConstraint("version > 0", name="version_positive"),
        CheckConstraint(
            "action IN ('comment.created','comment.updated','comment.approved',"
            "'comment.rejected','comment.hidden','comment.deleted')",
            name="action",
        ),
        Index("ix_community_comment_events_actor", "actor_id"),
    )


class CommentReport(TimestampMixin, Base):
    __tablename__ = "community_reports"
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    comment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("community_comments.id", ondelete="RESTRICT")
    )
    comment_version: Mapped[int] = mapped_column()
    reported_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    category: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(Text())
    status: Mapped[str] = mapped_column(String(20), default="open", server_default="open")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_reason: Mapped[str | None] = mapped_column(Text())

    __table_args__ = (
        ForeignKeyConstraint(
            ["comment_id", "comment_version"],
            ["community_comment_events.comment_id", "community_comment_events.version"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "comment_id",
            "comment_version",
            "reported_by",
            name="uq_community_reports_author_version",
        ),
        CheckConstraint("status IN ('open','resolved','dismissed')", name="status"),
        CheckConstraint("category IN ('spam','abuse','hate','off_topic','other')", name="category"),
        CheckConstraint("version > 0 AND comment_version > 0", name="version_positive"),
        CheckConstraint("length(trim(reason)) BETWEEN 1 AND 2000", name="reason_length"),
        CheckConstraint(
            "(status = 'open') = (resolved_by IS NULL) "
            "AND (resolved_by IS NULL) = (resolved_at IS NULL) "
            "AND (resolved_by IS NULL) = (resolution_reason IS NULL)",
            name="resolution_pair",
        ),
        CheckConstraint(
            "resolved_by IS NULL OR resolved_by <> reported_by", name="independent_resolution"
        ),
        Index("ix_community_reports_reporter", "reported_by", "created_at", "id"),
        Index("ix_community_reports_resolver", "resolved_by"),
        Index("ix_community_reports_queue", "status", "created_at", "id"),
    )


class ReportEvent(Base):
    __tablename__ = "community_report_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("community_reports.id", ondelete="RESTRICT")
    )
    version: Mapped[int] = mapped_column()
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    action: Mapped[str] = mapped_column(String(40))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB())
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("report_id", "version", name="uq_community_report_events_version"),
        CheckConstraint("version > 0", name="version_positive"),
        CheckConstraint(
            "action IN ('report.created','report.resolved','report.dismissed')", name="action"
        ),
        Index("ix_community_report_events_actor", "actor_id"),
    )
