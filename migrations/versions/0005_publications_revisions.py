"""Draft multilingual publications with immutable revisions and audit.

Revision ID: 0005_publications_revisions
Revises: 0004_reporters_reports
Create Date: 2026-10-07 12:40:50.442407
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_publications_revisions"
down_revision: str | None = "0004_reporters_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSIONS = (
    ("publications.read", "Consulter les publications et leur historique"),
    ("publications.write", "Creer les publications et rediger les traductions"),
    ("publications.restore", "Restaurer une revision en conservant l'historique"),
)


def seed_permissions() -> None:
    connection = op.get_bind()
    for code, description in PERMISSIONS:
        connection.execute(
            sa.text(
                "INSERT INTO permissions (code, description) VALUES (:code, :description) "
                "ON CONFLICT (code) DO NOTHING"
            ),
            {"code": code, "description": description},
        )
        for role in ("editor", "admin"):
            connection.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
                    "WHERE r.code = :role AND p.code = :permission "
                    "ON CONFLICT (role_id, permission_id) DO NOTHING"
                ),
                {"role": role, "permission": code},
            )


def upgrade() -> None:
    op.create_table(
        "editorial_publications",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("source_report_id", sa.UUID(), nullable=False),
        sa.Column("source_report_version", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("original_language", sa.String(length=5), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "original_language IN ('fr', 'ht', 'en')",
            name=op.f("ck_editorial_publications_original_language"),
        ),
        sa.CheckConstraint("status = 'draft'", name=op.f("ck_editorial_publications_status")),
        sa.CheckConstraint("version > 0", name=op.f("ck_editorial_publications_version_positive")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_editorial_publications_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_report_id", "source_report_version"],
            ["reporting_revisions.report_id", "reporting_revisions.version"],
            name=op.f("fk_editorial_publications_source_report_id_reporting_revisions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_report_id"],
            ["reporting_reports.id"],
            name=op.f("fk_editorial_publications_source_report_id_reporting_reports"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_editorial_publications")),
        sa.UniqueConstraint(
            "source_report_id", name=op.f("uq_editorial_publications_source_report_id")
        ),
    )
    op.create_index(
        "ix_editorial_publications_created",
        "editorial_publications",
        ["created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_editorial_publications_created_by",
        "editorial_publications",
        ["created_by"],
        unique=False,
    )
    op.create_table(
        "editorial_revisions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("publication_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version > 0", name=op.f("ck_editorial_revisions_version_positive")),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_editorial_revisions_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id"],
            ["editorial_publications.id"],
            name=op.f("fk_editorial_revisions_publication_id_editorial_publications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_editorial_revisions")),
        sa.UniqueConstraint("publication_id", "version", name="uq_editorial_revisions_version"),
    )
    op.create_index(
        "ix_editorial_revisions_actor_id", "editorial_revisions", ["actor_id"], unique=False
    )
    op.create_table(
        "editorial_translations",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("publication_id", sa.UUID(), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("updated_by", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "language IN ('fr', 'ht', 'en')", name=op.f("ck_editorial_translations_language")
        ),
        sa.CheckConstraint(
            "slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f("ck_editorial_translations_slug_format")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_editorial_translations_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id"],
            ["editorial_publications.id"],
            name=op.f("fk_editorial_translations_publication_id_editorial_publications"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_editorial_translations_updated_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_editorial_translations")),
        sa.UniqueConstraint("language", "slug", name="uq_editorial_translations_slug"),
        sa.UniqueConstraint(
            "publication_id", "language", name="uq_editorial_translations_language"
        ),
    )
    op.create_index(
        "ix_editorial_translations_created_by",
        "editorial_translations",
        ["created_by"],
        unique=False,
    )
    op.create_index(
        "ix_editorial_translations_updated_by",
        "editorial_translations",
        ["updated_by"],
        unique=False,
    )
    op.create_table(
        "editorial_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("publication_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('publication.created', 'translation.added', "
            "'translation.updated', 'publication.restored')",
            name=op.f("ck_editorial_events_action"),
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_editorial_events_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id", "version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name=op.f("fk_editorial_events_publication_id_editorial_revisions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id"],
            ["editorial_publications.id"],
            name=op.f("fk_editorial_events_publication_id_editorial_publications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_editorial_events")),
        sa.UniqueConstraint("publication_id", "version", name="uq_editorial_events_version"),
    )
    op.create_index("ix_editorial_events_actor_id", "editorial_events", ["actor_id"], unique=False)
    seed_permissions()
    op.execute("""
        CREATE FUNCTION editorial_keep_history() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Editorial history is immutable';
        END;
        $$
    """)
    for table in ("editorial_revisions", "editorial_events"):
        op.execute(
            sa.text(
                f"CREATE TRIGGER keep_history BEFORE UPDATE OR DELETE ON {table} "
                "FOR EACH ROW EXECUTE FUNCTION editorial_keep_history()"
            )
        )
    op.execute("""
        CREATE FUNCTION editorial_guard_origin() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF NOT EXISTS (
                    SELECT 1 FROM reporting_reports r JOIN reporting_revisions v
                        ON v.report_id = r.id AND v.version = r.version
                    WHERE r.id = NEW.source_report_id AND r.version = NEW.source_report_version
                        AND r.status = 'accepted' AND v.snapshot->>'status' = 'accepted'
                ) THEN
                    RAISE EXCEPTION 'Publication requires an accepted report revision';
                END IF;
            ELSE
                IF NEW.source_report_id IS DISTINCT FROM OLD.source_report_id
                    OR NEW.source_report_version IS DISTINCT FROM OLD.source_report_version
                    OR NEW.created_by IS DISTINCT FROM OLD.created_by
                    OR NEW.original_language IS DISTINCT FROM OLD.original_language
                    OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
                    RAISE EXCEPTION 'Publication origin is immutable';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER guard_origin BEFORE INSERT OR UPDATE ON editorial_publications
        FOR EACH ROW EXECUTE FUNCTION editorial_guard_origin()
    """)


def downgrade() -> None:
    connection = op.get_bind()
    for table in (
        "editorial_publications",
        "editorial_translations",
        "editorial_revisions",
        "editorial_events",
    ):
        if connection.scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {table})")):
            raise RuntimeError("Downgrade refused: editorial data and history must be preserved.")
    op.drop_index("ix_editorial_events_actor_id", table_name="editorial_events")
    op.drop_table("editorial_events")
    op.drop_index("ix_editorial_translations_updated_by", table_name="editorial_translations")
    op.drop_index("ix_editorial_translations_created_by", table_name="editorial_translations")
    op.drop_table("editorial_translations")
    op.drop_index("ix_editorial_revisions_actor_id", table_name="editorial_revisions")
    op.drop_table("editorial_revisions")
    op.drop_index("ix_editorial_publications_created_by", table_name="editorial_publications")
    op.drop_index("ix_editorial_publications_created", table_name="editorial_publications")
    op.drop_table("editorial_publications")
    op.execute("DROP FUNCTION editorial_guard_origin()")
    op.execute("DROP FUNCTION editorial_keep_history()")
    # Preserve the permission catalogue and customized grants during a rollback.
