import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    false,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from souplas.db.base import Base


class AnalyticsReceipt(Base):
    __tablename__ = "analytics_receipts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    publication_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    advertisement_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    source_version: Mapped[int] = mapped_column()
    language: Mapped[str] = mapped_column(String(5))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    viewed: Mapped[bool] = mapped_column(Boolean(), default=False, server_default=false())
    impressed: Mapped[bool] = mapped_column(Boolean(), default=False, server_default=false())
    clicked: Mapped[bool] = mapped_column(Boolean(), default=False, server_default=false())
    __table_args__ = (
        ForeignKeyConstraint(
            ["publication_id", "source_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["advertisement_id", "source_version"],
            ["advertising_events.advertisement_id", "advertising_events.version"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("(publication_id IS NULL) <> (advertisement_id IS NULL)", name="target"),
        CheckConstraint("language IN ('fr','ht','en') AND source_version > 0", name="source"),
        CheckConstraint("expires_at > created_at", name="expiry"),
        CheckConstraint(
            "(NOT viewed OR publication_id IS NOT NULL) AND "
            "(NOT impressed OR advertisement_id IS NOT NULL) AND (NOT clicked OR impressed)",
            name="actions",
        ),
        Index("ix_analytics_receipts_publication", "publication_id", "source_version"),
        Index("ix_analytics_receipts_advertisement", "advertisement_id", "source_version"),
        Index("ix_analytics_receipts_expiry", "expires_at"),
    )


class AnalyticsDailyCount(Base):
    __tablename__ = "analytics_daily_counts"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    day: Mapped[date] = mapped_column(Date())
    publication_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    advertisement_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    source_version: Mapped[int] = mapped_column()
    language: Mapped[str] = mapped_column(String(5))
    event: Mapped[str] = mapped_column(String(30))
    count: Mapped[int] = mapped_column(BigInteger(), default=1, server_default="1")
    __table_args__ = (
        ForeignKeyConstraint(
            ["publication_id", "source_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["advertisement_id", "source_version"],
            ["advertising_events.advertisement_id", "advertising_events.version"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "day",
            "publication_id",
            "source_version",
            "language",
            "event",
            name="uq_analytics_daily_publication",
        ),
        UniqueConstraint(
            "day",
            "advertisement_id",
            "source_version",
            "language",
            "event",
            name="uq_analytics_daily_advertisement",
        ),
        CheckConstraint("(publication_id IS NULL) <> (advertisement_id IS NULL)", name="target"),
        CheckConstraint(
            "language IN ('fr','ht','en') AND source_version > 0 AND count > 0", name="source_count"
        ),
        CheckConstraint(
            "(publication_id IS NOT NULL AND event = 'article.view') OR "
            "(advertisement_id IS NOT NULL AND event IN ('ad.impression','ad.click'))",
            name="event",
        ),
        Index("ix_analytics_daily_publication", "publication_id", "source_version"),
        Index("ix_analytics_daily_advertisement", "advertisement_id", "source_version"),
    )
