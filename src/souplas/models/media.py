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


class MediaAsset(TimestampMixin, Base):
    __tablename__ = "media_assets"
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    storage_key: Mapped[str] = mapped_column(String(50), unique=True)
    content_type: Mapped[str] = mapped_column(String(30))
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column()
    width: Mapped[int] = mapped_column()
    height: Mapped[int] = mapped_column()
    title: Mapped[str] = mapped_column(String(200))
    credit: Mapped[str] = mapped_column(String(300))
    license: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    archived_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(
            "width > 0 AND height > 0 AND size_bytes > 0 AND version > 0", name="positive_values"
        ),
        CheckConstraint(
            "content_type IN ('image/jpeg', 'image/png', 'image/webp')", name="content_type"
        ),
        CheckConstraint("status IN ('active', 'archived')", name="status"),
        CheckConstraint(
            "(status = 'archived') = (archived_at IS NOT NULL) "
            "AND (archived_at IS NULL) = (archived_by IS NULL)",
            name="archive_pair",
        ),
        Index("ix_media_assets_uploaded_by", "uploaded_by"),
        Index("ix_media_assets_archived_by", "archived_by"),
        Index("ix_media_assets_created", "created_at", "id"),
    )


class MediaEvent(Base):
    __tablename__ = "media_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    media_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("media_assets.id", ondelete="RESTRICT"))
    version: Mapped[int] = mapped_column()
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    action: Mapped[str] = mapped_column(String(30))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB(), default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("media_id", "version", name="uq_media_events_version"),
        CheckConstraint("action IN ('media.uploaded', 'media.archived')", name="action"),
        CheckConstraint("version > 0", name="version_positive"),
        Index("ix_media_events_actor_id", "actor_id"),
    )


class PublicationMedia(Base):
    __tablename__ = "editorial_media"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publication_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("editorial_publications.id", ondelete="RESTRICT")
    )
    media_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("media_assets.id", ondelete="RESTRICT"))
    language: Mapped[str] = mapped_column(String(5))
    position: Mapped[int] = mapped_column()
    is_cover: Mapped[bool] = mapped_column(default=False, server_default="false")
    alt_text: Mapped[str] = mapped_column(String(1000))
    caption: Mapped[str | None] = mapped_column(Text())

    __table_args__ = (
        ForeignKeyConstraint(
            ["publication_id", "language"],
            ["editorial_translations.publication_id", "editorial_translations.language"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("publication_id", "language", "media_id", name="uq_editorial_media_asset"),
        UniqueConstraint(
            "publication_id", "language", "position", name="uq_editorial_media_position"
        ),
        CheckConstraint("position >= 0 AND position < 20", name="position"),
        CheckConstraint("length(trim(alt_text)) > 0", name="alt_text"),
        Index(
            "uq_editorial_media_cover",
            "publication_id",
            "language",
            unique=True,
            postgresql_where=text("is_cover"),
        ),
        Index("ix_editorial_media_media_id", "media_id"),
    )


class LiveMedia(Base):
    __tablename__ = "editorial_live_media"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    publication_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("editorial_publications.id", ondelete="RESTRICT")
    )
    version: Mapped[int] = mapped_column()
    media_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("media_assets.id", ondelete="RESTRICT"))
    language: Mapped[str] = mapped_column(String(5))
    position: Mapped[int] = mapped_column()
    is_cover: Mapped[bool] = mapped_column()
    alt_text: Mapped[str] = mapped_column(String(1000))
    caption: Mapped[str | None] = mapped_column(Text())

    __table_args__ = (
        ForeignKeyConstraint(
            ["publication_id", "language"],
            ["editorial_live_translations.publication_id", "editorial_live_translations.language"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["publication_id", "version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "publication_id", "language", "media_id", name="uq_editorial_live_media_asset"
        ),
        UniqueConstraint(
            "publication_id", "language", "position", name="uq_editorial_live_media_position"
        ),
        CheckConstraint("position >= 0 AND position < 20 AND version > 0", name="positive_values"),
        CheckConstraint("length(trim(alt_text)) > 0", name="alt_text"),
        Index("ix_editorial_live_media_media_id", "media_id"),
    )
