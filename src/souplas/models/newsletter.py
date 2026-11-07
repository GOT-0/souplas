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
from sqlalchemy.dialects.postgresql import CITEXT, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from souplas.db.base import Base, TimestampMixin


class NewsletterSubscriber(TimestampMixin, Base):
    __tablename__ = "newsletter_subscribers"
    __mapper_args__ = {"eager_defaults": True}
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(CITEXT(), unique=True)
    language: Mapped[str] = mapped_column(String(5))
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    generation: Mapped[int] = mapped_column(default=0, server_default="0")
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unsubscribed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    unsubscribe_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    unsubscribe_ciphertext: Mapped[str | None] = mapped_column(Text())
    __table_args__ = (
        CheckConstraint("language IN ('fr','ht','en')", name="language"),
        CheckConstraint("status IN ('pending','active','unsubscribed')", name="status"),
        CheckConstraint("version > 0 AND generation >= 0", name="version_positive"),
        CheckConstraint(
            "status <> 'active' OR (confirmed_at IS NOT NULL "
            "AND unsubscribe_hash IS NOT NULL AND unsubscribe_ciphertext IS NOT NULL)",
            name="confirmed_consent",
        ),
        CheckConstraint(
            "status <> 'unsubscribed' OR unsubscribed_at IS NOT NULL", name="unsubscribed"
        ),
        Index("ix_newsletter_subscribers_audience", "status", "language", "id"),
    )


class NewsletterConfirmation(Base):
    __tablename__ = "newsletter_confirmations"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subscriber_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("newsletter_subscribers.id", ondelete="RESTRICT")
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (Index("ix_newsletter_confirmations_subscriber", "subscriber_id"),)


class NewsletterSubscriberEvent(Base):
    __tablename__ = "newsletter_subscriber_events"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subscriber_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("newsletter_subscribers.id", ondelete="RESTRICT")
    )
    version: Mapped[int] = mapped_column()
    action: Mapped[str] = mapped_column(String(40))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB())
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    __table_args__ = (
        UniqueConstraint(
            "subscriber_id", "version", name="uq_newsletter_subscriber_events_version"
        ),
        CheckConstraint("version > 0", name="version_positive"),
        CheckConstraint(
            "action IN ('subscription.requested','subscription.confirmed',"
            "'subscription.unsubscribed')",
            name="action",
        ),
    )


class NewsletterCampaign(TimestampMixin, Base):
    __tablename__ = "newsletter_campaigns"
    __mapper_args__ = {"eager_defaults": True}
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    language: Mapped[str] = mapped_column(String(5))
    subject: Mapped[str] = mapped_column(String(200))
    introduction: Mapped[str] = mapped_column(Text())
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    version: Mapped[int] = mapped_column(default=1, server_default="1")
    queued_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recipient_count: Mapped[int] = mapped_column(default=0, server_default="0")
    __table_args__ = (
        CheckConstraint("language IN ('fr','ht','en')", name="language"),
        CheckConstraint("status IN ('draft','queued','cancelled')", name="status"),
        CheckConstraint("version > 0 AND recipient_count >= 0", name="version_positive"),
        CheckConstraint("(queued_by IS NULL) = (queued_at IS NULL)", name="queue_pair"),
        CheckConstraint("status <> 'queued' OR queued_by IS NOT NULL", name="queue_actor"),
        CheckConstraint("queued_by IS NULL OR queued_by <> created_by", name="independent_release"),
        Index("ix_newsletter_campaigns_creator", "created_by"),
        Index("ix_newsletter_campaigns_queue_actor", "queued_by"),
        Index("ix_newsletter_campaigns_created", "created_at", "id"),
    )


class NewsletterArticle(Base):
    __tablename__ = "newsletter_articles"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("newsletter_campaigns.id", ondelete="RESTRICT")
    )
    publication_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    source_revision: Mapped[int] = mapped_column()
    position: Mapped[int] = mapped_column()
    slug: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(200))
    excerpt: Mapped[str] = mapped_column(Text())
    __table_args__ = (
        ForeignKeyConstraint(
            ["publication_id", "source_revision"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("campaign_id", "position", name="uq_newsletter_articles_position"),
        UniqueConstraint(
            "campaign_id", "publication_id", name="uq_newsletter_articles_publication"
        ),
        CheckConstraint("position >= 0 AND position < 20 AND source_revision > 0", name="position"),
        Index("ix_newsletter_articles_source", "publication_id", "source_revision"),
    )


class NewsletterCampaignEvent(Base):
    __tablename__ = "newsletter_campaign_events"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    campaign_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("newsletter_campaigns.id", ondelete="RESTRICT")
    )
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    version: Mapped[int] = mapped_column()
    action: Mapped[str] = mapped_column(String(40))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB())
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    __table_args__ = (
        UniqueConstraint("campaign_id", "version", name="uq_newsletter_campaign_events_version"),
        CheckConstraint("version > 0", name="version_positive"),
        CheckConstraint(
            "action IN ('campaign.created','campaign.updated','campaign.queued',"
            "'campaign.cancelled')",
            name="action",
        ),
        Index("ix_newsletter_campaign_events_actor", "actor_id"),
    )


class NewsletterDelivery(Base):
    __tablename__ = "newsletter_deliveries"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subscriber_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("newsletter_subscribers.id", ondelete="RESTRICT")
    )
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("newsletter_campaigns.id", ondelete="RESTRICT")
    )
    confirmation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("newsletter_confirmations.id", ondelete="RESTRICT")
    )
    generation: Mapped[int] = mapped_column()
    kind: Mapped[str] = mapped_column(String(20))
    payload_ciphertext: Mapped[str | None] = mapped_column(Text())
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    attempts: Mapped[int] = mapped_column(default=0, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    lease_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    __table_args__ = (
        UniqueConstraint(
            "campaign_id", "subscriber_id", "generation", name="uq_newsletter_deliveries_recipient"
        ),
        CheckConstraint("kind IN ('confirmation','welcome','campaign')", name="kind"),
        CheckConstraint("status IN ('pending','sent','discarded','failed')", name="status"),
        CheckConstraint("attempts >= 0 AND generation >= 0", name="attempts"),
        CheckConstraint(
            "(kind = 'campaign') = (campaign_id IS NOT NULL) "
            "AND (kind = 'confirmation') = (confirmation_id IS NOT NULL)",
            name="source_pair",
        ),
        CheckConstraint(
            "(status = 'pending') = (payload_ciphertext IS NOT NULL)", name="payload_pair"
        ),
        CheckConstraint("(status = 'sent') = (delivered_at IS NOT NULL)", name="delivery_pair"),
        CheckConstraint("(lease_id IS NULL) = (locked_until IS NULL)", name="lease_pair"),
        Index("ix_newsletter_deliveries_subscriber", "subscriber_id", "status"),
        Index("ix_newsletter_deliveries_confirmation", "confirmation_id"),
        Index(
            "ix_newsletter_deliveries_ready",
            "status",
            "next_attempt_at",
            "locked_until",
            "created_at",
        ),
    )
