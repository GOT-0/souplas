"""Proposals, assignments, reports, sources and retained history.

Revision ID: 0004_reporters_reports
Revises: 0003_authentication
Create Date: 2026-10-07 11:59:20.714757
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_reporters_reports"
down_revision: str | None = "0003_authentication"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSIONS = (
    ("reporting.propose", "Proposer et soumettre ses sujets", ("reporter", "admin")),
    ("reporting.read_own", "Consulter ses sujets et rapports affectes", ("reporter", "admin")),
    ("reporting.write_own", "Rediger et soumettre ses rapports affectes", ("reporter", "admin")),
    ("reporting.read_all", "Consulter tous les sujets et rapports", ("editor", "admin")),
    ("reporting.manage", "Decider des sujets et affecter les reporters", ("editor", "admin")),
    ("reporting.review", "Examiner les rapports soumis", ("editor", "admin")),
)


def seed_permissions() -> None:
    connection = op.get_bind()
    for code, description, roles in PERMISSIONS:
        connection.execute(
            sa.text(
                "INSERT INTO permissions (code, description) VALUES (:code, :description) "
                "ON CONFLICT (code) DO NOTHING"
            ),
            {"code": code, "description": description},
        )
        for role in roles:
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
        "reporting_proposals",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("author_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("location", sa.String(length=200), nullable=True),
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
            "status IN ('draft', 'submitted', 'accepted', 'rejected')",
            name=op.f("ck_reporting_proposals_status"),
        ),
        sa.CheckConstraint("version > 0", name=op.f("ck_reporting_proposals_version_positive")),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_reporting_proposals_author_id_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reporting_proposals")),
    )
    op.create_index(
        "ix_reporting_proposals_author_created",
        "reporting_proposals",
        ["author_id", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_reporting_proposals_status_created",
        "reporting_proposals",
        ["status", "created_at", "id"],
        unique=False,
    )
    op.create_table(
        "reporting_assignments",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("proposal_id", sa.UUID(), nullable=False),
        sa.Column("reporter_id", sa.UUID(), nullable=False),
        sa.Column("assigned_by", sa.UUID(), nullable=False),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by", sa.UUID(), nullable=True),
        sa.CheckConstraint(
            "(revoked_at IS NULL) = (revoked_by IS NULL)",
            name=op.f("ck_reporting_assignments_revocation_pair"),
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by"],
            ["users.id"],
            name=op.f("fk_reporting_assignments_assigned_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["proposal_id"],
            ["reporting_proposals.id"],
            name=op.f("fk_reporting_assignments_proposal_id_reporting_proposals"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reporter_id"],
            ["users.id"],
            name=op.f("fk_reporting_assignments_reporter_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["revoked_by"],
            ["users.id"],
            name=op.f("fk_reporting_assignments_revoked_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reporting_assignments")),
    )
    op.create_index(
        "ix_reporting_assignments_assigned_by",
        "reporting_assignments",
        ["assigned_by"],
        unique=False,
    )
    op.create_index(
        "ix_reporting_assignments_reporter_id",
        "reporting_assignments",
        ["reporter_id"],
        unique=False,
    )
    op.create_index(
        "ix_reporting_assignments_revoked_by", "reporting_assignments", ["revoked_by"], unique=False
    )
    op.create_index(
        "uq_reporting_assignments_active",
        "reporting_assignments",
        ["proposal_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_table(
        "reporting_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("proposal_id", sa.UUID(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_reporting_events_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["proposal_id"],
            ["reporting_proposals.id"],
            name=op.f("fk_reporting_events_proposal_id_reporting_proposals"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reporting_events")),
    )
    op.create_index("ix_reporting_events_actor_id", "reporting_events", ["actor_id"], unique=False)
    op.create_index(
        "ix_reporting_events_proposal_time",
        "reporting_events",
        ["proposal_id", "occurred_at", "id"],
        unique=False,
    )
    op.create_table(
        "reporting_reports",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("proposal_id", sa.UUID(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False),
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
            "language IN ('fr', 'ht', 'en')", name=op.f("ck_reporting_reports_language")
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'submitted', 'changes_requested', 'accepted')",
            name=op.f("ck_reporting_reports_status"),
        ),
        sa.CheckConstraint("version > 0", name=op.f("ck_reporting_reports_version_positive")),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_reporting_reports_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["proposal_id"],
            ["reporting_proposals.id"],
            name=op.f("fk_reporting_reports_proposal_id_reporting_proposals"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reporting_reports")),
        sa.UniqueConstraint("proposal_id", name=op.f("uq_reporting_reports_proposal_id")),
    )
    op.create_index(
        "ix_reporting_reports_created_by", "reporting_reports", ["created_by"], unique=False
    )
    op.create_index(
        "ix_reporting_reports_status_created",
        "reporting_reports",
        ["status", "created_at", "id"],
        unique=False,
    )
    op.create_table(
        "reporting_revisions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("report_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("version > 0", name=op.f("ck_reporting_revisions_version_positive")),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_reporting_revisions_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["reporting_reports.id"],
            name=op.f("fk_reporting_revisions_report_id_reporting_reports"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reporting_revisions")),
    )
    op.create_index(
        "ix_reporting_revisions_actor_id", "reporting_revisions", ["actor_id"], unique=False
    )
    op.create_index(
        "uq_reporting_revisions_version",
        "reporting_revisions",
        ["report_id", "version"],
        unique=True,
    )
    op.create_table(
        "reporting_sources",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("report_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=200), nullable=False),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.CheckConstraint("position >= 0", name=op.f("ck_reporting_sources_position_nonnegative")),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["reporting_reports.id"],
            name=op.f("fk_reporting_sources_report_id_reporting_reports"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reporting_sources")),
    )
    op.create_index(
        "uq_reporting_sources_position", "reporting_sources", ["report_id", "position"], unique=True
    )
    seed_permissions()
    # History is append-only even if application code accidentally issues an update/delete.
    op.execute("""
        CREATE FUNCTION reporting_keep_history() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Reporting history is immutable';
        END;
        $$
    """)
    for table in ("reporting_events", "reporting_revisions"):
        op.execute(
            sa.text(
                f"CREATE TRIGGER keep_history BEFORE UPDATE OR DELETE ON {table} "
                "FOR EACH ROW EXECUTE FUNCTION reporting_keep_history()"
            )
        )


def downgrade() -> None:
    connection = op.get_bind()
    for table in (
        "reporting_proposals",
        "reporting_assignments",
        "reporting_reports",
        "reporting_sources",
        "reporting_revisions",
        "reporting_events",
    ):
        if connection.scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {table})")):
            raise RuntimeError("Downgrade refused: reporting data and history must be preserved.")
    op.drop_index("uq_reporting_sources_position", table_name="reporting_sources")
    op.drop_table("reporting_sources")
    op.drop_index("uq_reporting_revisions_version", table_name="reporting_revisions")
    op.drop_index("ix_reporting_revisions_actor_id", table_name="reporting_revisions")
    op.drop_table("reporting_revisions")
    op.drop_index("ix_reporting_reports_status_created", table_name="reporting_reports")
    op.drop_index("ix_reporting_reports_created_by", table_name="reporting_reports")
    op.drop_table("reporting_reports")
    op.drop_index("ix_reporting_events_proposal_time", table_name="reporting_events")
    op.drop_index("ix_reporting_events_actor_id", table_name="reporting_events")
    op.drop_table("reporting_events")
    op.drop_index(
        "uq_reporting_assignments_active",
        table_name="reporting_assignments",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.drop_index("ix_reporting_assignments_revoked_by", table_name="reporting_assignments")
    op.drop_index("ix_reporting_assignments_reporter_id", table_name="reporting_assignments")
    op.drop_index("ix_reporting_assignments_assigned_by", table_name="reporting_assignments")
    op.drop_table("reporting_assignments")
    op.drop_index("ix_reporting_proposals_status_created", table_name="reporting_proposals")
    op.drop_index("ix_reporting_proposals_author_created", table_name="reporting_proposals")
    op.drop_table("reporting_proposals")
    op.execute("DROP FUNCTION reporting_keep_history()")
    # Retain the permission catalogue and any custom grants, as in 0002_rbac_catalog.
