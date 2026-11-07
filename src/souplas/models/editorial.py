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


class Publication(TimestampMixin, Base):
    __tablename__ = "editorial_publications"
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reporting_reports.id", ondelete="RESTRICT"), unique=True
    )
    source_report_version: Mapped[int] = mapped_column()
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    original_language: Mapped[str] = mapped_column(String(5))
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    published_version: Mapped[int | None] = mapped_column()
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        ForeignKeyConstraint(
            ["source_report_id", "source_report_version"],
            ["reporting_revisions.report_id", "reporting_revisions.version"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("original_language IN ('fr', 'ht', 'en')", name="original_language"),
        ForeignKeyConstraint(
            ["id", "published_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name="fk_editorial_publications_published_revision",
            use_alter=True,
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('draft', 'submitted', 'changes_requested', "
            "'approved', 'published', 'withdrawn')",
            name="status",
        ),
        CheckConstraint(
            "(published_version IS NULL) = (published_at IS NULL)", name="release_pair"
        ),
        CheckConstraint(
            "published_version IS NULL OR (published_version > 0 AND published_version < version)",
            name="release_version",
        ),
        CheckConstraint(
            "(status IN ('approved', 'published')) = (approved_by IS NOT NULL)",
            name="approval_pair",
        ),
        CheckConstraint(
            "status NOT IN ('submitted', 'approved', 'published') OR submitted_by IS NOT NULL",
            name="submission_actor",
        ),
        CheckConstraint(
            "approved_by IS NULL OR (approved_by <> created_by AND approved_by <> submitted_by)",
            name="independent_approval",
        ),
        CheckConstraint("version > 0", name="version_positive"),
        Index("ix_editorial_publications_submitted_by", "submitted_by"),
        Index("ix_editorial_publications_approved_by", "approved_by"),
        Index("ix_editorial_publications_created_by", "created_by"),
        Index("ix_editorial_publications_created", "created_at", "id"),
    )


class PublicationTranslation(TimestampMixin, Base):
    __tablename__ = "editorial_translations"
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publication_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("editorial_publications.id", ondelete="RESTRICT")
    )
    language: Mapped[str] = mapped_column(String(5))
    slug: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(200))
    excerpt: Mapped[str] = mapped_column(Text())
    body: Mapped[str] = mapped_column(Text())
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    updated_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))

    __table_args__ = (
        UniqueConstraint("publication_id", "language", name="uq_editorial_translations_language"),
        UniqueConstraint("language", "slug", name="uq_editorial_translations_slug"),
        CheckConstraint("language IN ('fr', 'ht', 'en')", name="language"),
        CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug_format"),
        Index("ix_editorial_translations_created_by", "created_by"),
        Index("ix_editorial_translations_updated_by", "updated_by"),
    )


class PublicationRevision(Base):
    __tablename__ = "editorial_revisions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publication_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("editorial_publications.id", ondelete="RESTRICT")
    )
    version: Mapped[int] = mapped_column()
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("publication_id", "version", name="uq_editorial_revisions_version"),
        CheckConstraint("version > 0", name="version_positive"),
        Index("ix_editorial_revisions_actor_id", "actor_id"),
    )


class PublicationEvent(Base):
    __tablename__ = "editorial_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publication_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("editorial_publications.id", ondelete="RESTRICT")
    )
    version: Mapped[int] = mapped_column()
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    action: Mapped[str] = mapped_column(String(50))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB(), default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["publication_id", "version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("publication_id", "version", name="uq_editorial_events_version"),
        CheckConstraint(
            "action IN ('publication.created', 'translation.added', "
            "'translation.updated', 'publication.restored', 'publication.submitted', "
            "'publication.approved', 'publication.changes_requested', 'publication.published', "
            "'publication.reopened', 'publication.withdrawn', 'media.attached', "
            "'media.updated', 'media.detached')",
            name="action",
        ),
        Index("ix_editorial_events_actor_id", "actor_id"),
    )


class LiveTranslation(Base):
    __tablename__ = "editorial_live_translations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publication_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("editorial_publications.id", ondelete="RESTRICT")
    )
    version: Mapped[int] = mapped_column()
    language: Mapped[str] = mapped_column(String(5))
    slug: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(200))
    excerpt: Mapped[str] = mapped_column(Text())
    body: Mapped[str] = mapped_column(Text())

    __table_args__ = (
        ForeignKeyConstraint(
            ["publication_id", "version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("publication_id", "language", name="uq_editorial_live_language"),
        UniqueConstraint("language", "slug", name="uq_editorial_live_slug"),
        CheckConstraint("language IN ('fr', 'ht', 'en')", name="language"),
        CheckConstraint("version > 0", name="version_positive"),
    )
