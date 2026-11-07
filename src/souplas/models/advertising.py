import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from souplas.db.base import Base, TimestampMixin


class Advertisement(TimestampMixin, Base):
    __tablename__ = "advertising_campaigns"
    __mapper_args__ = {"eager_defaults": True}
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    advertiser_name: Mapped[str] = mapped_column(String(200))
    headline: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text())
    destination_url: Mapped[str] = mapped_column(Text())
    language: Mapped[str] = mapped_column(String(5))
    placement: Mapped[str] = mapped_column(String(20))
    priority: Mapped[int] = mapped_column(default=0, server_default="0")
    media_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("media_assets.id", ondelete="RESTRICT")
    )
    alt_text: Mapped[str | None] = mapped_column(String(1000))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    activated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        CheckConstraint("language IN ('fr','ht','en')", name="language"),
        CheckConstraint("placement IN ('homepage','article','sidebar')", name="placement"),
        CheckConstraint("status IN ('draft','active','paused','archived')", name="status"),
        CheckConstraint("ends_at > starts_at", name="schedule"),
        CheckConstraint("version > 0 AND priority BETWEEN 0 AND 100", name="version_priority"),
        CheckConstraint("(media_id IS NULL) = (alt_text IS NULL)", name="image_pair"),
        CheckConstraint(
            "(activated_by IS NULL) = (activated_at IS NULL) "
            "AND (status NOT IN ('active','paused') OR activated_by IS NOT NULL)",
            name="activation_pair",
        ),
        CheckConstraint(
            "activated_by IS NULL OR activated_by <> created_by", name="independent_activation"
        ),
        Index("ix_advertising_campaigns_creator", "created_by"),
        Index("ix_advertising_campaigns_activator", "activated_by"),
        Index("ix_advertising_campaigns_media", "media_id"),
        Index(
            "ix_advertising_campaigns_public",
            "language",
            "placement",
            "starts_at",
            "ends_at",
            "priority",
            postgresql_where=text("status = 'active'"),
        ),
    )


class AdvertisementEvent(Base):
    __tablename__ = "advertising_events"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    advertisement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("advertising_campaigns.id", ondelete="RESTRICT")
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    version: Mapped[int] = mapped_column()
    action: Mapped[str] = mapped_column(String(40))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB())
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    __table_args__ = (
        UniqueConstraint("advertisement_id", "version", name="uq_advertising_events_version"),
        CheckConstraint("version > 0", name="version_positive"),
        CheckConstraint(
            "action IN ('advertisement.created','advertisement.updated',"
            "'advertisement.activated','advertisement.paused','advertisement.archived')",
            name="action",
        ),
        Index("ix_advertising_events_actor", "actor_id"),
    )
