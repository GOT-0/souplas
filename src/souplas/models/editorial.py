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
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from souplas.db.base import Base, TimestampMixin

SCOPE_CONSTRAINT = """
COALESCE(CASE
    WHEN geographic_scope IS NULL THEN
        category IS NULL AND country_code IS NULL
        AND department_code IS NULL AND locality IS NULL
        AND cardinality(topics) = 0
    WHEN geographic_scope = 'regional' THEN
        country_code = 'HT'
        AND (department_code IS NOT NULL OR geography_needs_review)
        AND (category IS NOT NULL OR geography_needs_review)
    WHEN geographic_scope = 'national' THEN
        country_code = 'HT' AND department_code IS NULL AND locality IS NULL
        AND (category IS NOT NULL OR geography_needs_review)
    WHEN geographic_scope = 'international' THEN
        country_code IS NOT NULL AND country_code <> 'HT'
        AND department_code IS NULL AND category IS NOT NULL
    ELSE false
END, false)
"""

CATEGORY_CONSTRAINT = """
category IS NULL OR category IN (
    'editorial','economie','sport','societe','culture','politique',
    'geopolitique','education','sante','environnement',
    'technologie-numerique','justice-securite','sciences-recherche',
    'faits-marquants'
)
"""

TOPICS_CONSTRAINT = """
topics <@ ARRAY[
    'editorial','economie','sport','societe','culture','politique',
    'geopolitique','education','sante','environnement',
    'technologie-numerique','justice-securite','sciences-recherche',
    'faits-marquants','initiatives-citoyennes'
]::varchar[]
"""


class Publication(TimestampMixin, Base):
    __tablename__ = "editorial_publications"
    __mapper_args__ = {"eager_defaults": True}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_report_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reporting_reports.id", ondelete="RESTRICT"), unique=True
    )
    source_report_version: Mapped[int | None] = mapped_column()
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    original_language: Mapped[str] = mapped_column(String(5))
    signature: Mapped[str | None] = mapped_column(String(200))
    first_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    geographic_scope: Mapped[str | None] = mapped_column(String(15))
    category: Mapped[str | None] = mapped_column(String(40))
    country_code: Mapped[str | None] = mapped_column(
        String(2),
        ForeignKey("geo_countries.code", name="fk_editorial_country", ondelete="RESTRICT"),
    )
    department_code: Mapped[str | None] = mapped_column(
        String(5),
        ForeignKey(
            "geo_haiti_departments.code", name="fk_editorial_department", ondelete="RESTRICT"
        ),
    )
    locality: Mapped[str | None] = mapped_column(String(120))
    legacy_category: Mapped[str | None] = mapped_column(String(40))
    geography_needs_review: Mapped[bool] = mapped_column(default=False, server_default="false")
    topics: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list, server_default="{}")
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
        CheckConstraint(
            "(source_report_id IS NULL) = (source_report_version IS NULL)",
            name="source_report_pair",
        ),
        ForeignKeyConstraint(
            ["source_report_id", "source_report_version"],
            ["reporting_revisions.report_id", "reporting_revisions.version"],
            ondelete="RESTRICT",
        ),
        CheckConstraint("original_language IN ('fr', 'ht', 'en')", name="original_language"),
        CheckConstraint(
            SCOPE_CONSTRAINT,
            name="taxonomy_scope_category",
        ),
        CheckConstraint(
            CATEGORY_CONSTRAINT,
            name="taxonomy_category",
        ),
        CheckConstraint(
            TOPICS_CONSTRAINT,
            name="taxonomy_topics",
        ),
        ForeignKeyConstraint(
            ["id", "published_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name="fk_editorial_publications_published_revision",
            use_alter=True,
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "status IN ('draft', 'submitted', 'changes_requested', 'rejected', "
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
        CheckConstraint("version > 0", name="version_positive"),
        Index("ix_editorial_publications_submitted_by", "submitted_by"),
        Index("ix_editorial_publications_approved_by", "approved_by"),
        Index("ix_editorial_publications_created_by", "created_by"),
        Index("ix_editorial_publications_created", "created_at", "id"),
        Index("ix_editorial_publications_scope_category", "geographic_scope", "category"),
        Index(
            "ix_editorial_publications_geo",
            "geographic_scope",
            "department_code",
            "country_code",
            "category",
        ),
        Index("ix_editorial_publications_topics", "topics", postgresql_using="gin"),
    )


class Country(Base):
    __tablename__ = "geo_countries"
    code: Mapped[str] = mapped_column(String(2), primary_key=True)
    alpha3: Mapped[str] = mapped_column(String(3), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    continent: Mapped[str] = mapped_column(String(20))


class HaitiDepartment(Base):
    __tablename__ = "geo_haiti_departments"
    code: Mapped[str] = mapped_column(String(5), primary_key=True)
    name: Mapped[str] = mapped_column(String(50))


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
    body_document: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    public_references: Mapped[str] = mapped_column(Text(), default="", server_default="")
    references_document: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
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


class TranslationWorkflow(Base):
    __tablename__ = "editorial_translation_workflows"

    publication_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("editorial_publications.id", ondelete="RESTRICT"), primary_key=True
    )
    language: Mapped[str] = mapped_column(String(5), primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    source_version: Mapped[int | None] = mapped_column()
    instructions: Mapped[str | None] = mapped_column(Text())
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    submitted_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    approved_version: Mapped[int | None] = mapped_column()
    published_version: Mapped[int | None] = mapped_column()
    first_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    public_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    content_fingerprint: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (
        CheckConstraint("language IN ('fr', 'ht', 'en')", name="language"),
        CheckConstraint(
            "status IN ('draft', 'submitted', 'changes_requested', 'rejected', 'approved', "
            "'published', 'withdrawn')",
            name="status",
        ),
        ForeignKeyConstraint(
            ["publication_id", "source_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name="fk_translation_workflow_source_revision",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["publication_id", "approved_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name="fk_translation_workflow_approved_revision",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["publication_id", "published_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name="fk_translation_workflow_published_revision",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "(published_version IS NULL) = (published_at IS NULL)", name="release_pair"
        ),
        Index("ix_editorial_translation_assignee", "assigned_to", "status"),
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
            "action IN ('publication.signature_updated', 'publication.created', "
            "'taxonomy.updated', 'translation.added', "
            "'translation.updated', 'translation.assigned', 'translation.submitted', "
            "'translation.approved', 'translation.changes_requested', 'translation.rejected', "
            "'translation.published', 'translation.reopened', "
            "'translation.withdrawn', 'publication.restored', 'publication.submitted', "
            "'publication.approved', 'publication.changes_requested', 'publication.rejected', "
            "'publication.published', "
            "'publication.reopened', 'publication.withdrawn', 'media.attached', "
            "'media.updated', 'media.detached')",
            name="action",
        ),
        Index("ix_editorial_events_actor_id", "actor_id"),
        Index(
            "ix_editorial_events_first_release",
            "publication_id",
            "occurred_at",
            postgresql_where=text("action = 'publication.published'"),
        ),
    )


class WithdrawalRequest(Base):
    __tablename__ = "editorial_withdrawal_requests"

    publication_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    public_version: Mapped[int]
    requested_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(Text())
    status: Mapped[str] = mapped_column(String(10))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_reason: Mapped[str | None] = mapped_column(Text())
    decision_public_version: Mapped[int | None]

    __table_args__ = (
        ForeignKeyConstraint(
            ["publication_id", "public_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name="fk_withdrawal_requested_revision",
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["publication_id", "decision_public_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name="fk_withdrawal_decided_revision",
            ondelete="RESTRICT",
        ),
        CheckConstraint("length(trim(reason)) BETWEEN 1 AND 2000", name="reason"),
        CheckConstraint(
            "(status = 'pending' AND decided_by IS NULL AND decided_at IS NULL AND "
            "decision_reason IS NULL AND decision_public_version IS NULL) OR "
            "(status IN ('accepted','refused') AND decided_by IS NOT NULL AND decided_at "
            "IS NOT NULL AND decision_public_version IS NOT NULL AND decision_reason IS NOT NULL "
            "AND length(trim(decision_reason)) BETWEEN 1 AND 2000)",
            name="decision",
        ),
        Index(
            "uq_withdrawal_pending",
            "publication_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
        ),
        Index("ix_withdrawal_status_time", "status", "requested_at"),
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
    body_document: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    public_references: Mapped[str] = mapped_column(Text(), default="", server_default="")
    references_document: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    signature: Mapped[str | None] = mapped_column(String(200))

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


class HomepageSelection(Base):
    __tablename__ = "editorial_homepage_selection"

    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(default=1)
    publication_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), default=list
    )

    __table_args__ = (
        CheckConstraint("id = 1", name="singleton"),
        CheckConstraint("version > 0", name="version_positive"),
        CheckConstraint("cardinality(publication_ids) <= 3", name="max_three"),
    )


class HomepageSelectionEvent(Base):
    __tablename__ = "editorial_homepage_selection_events"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    version: Mapped[int] = mapped_column()
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    publication_ids: Mapped[list[uuid.UUID]] = mapped_column(ARRAY(UUID(as_uuid=True)))
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )

    __table_args__ = (UniqueConstraint("version", name="uq_homepage_selection_event_version"),)
