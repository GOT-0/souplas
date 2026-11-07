"""Comments reports and immutable moderation audit

Revision ID: 0008_community
Revises: 0007_media
Create Date: 2026-10-07 15:23:34.761209
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0008_community"
down_revision: str | None = "0007_media"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def install_guards() -> None:
    for table in ("community_comment_events", "community_report_events"):
        op.execute(
            f"CREATE TRIGGER keep_history BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION editorial_keep_history()"
        )
    op.execute("""
        CREATE FUNCTION community_guard_comment() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Comments and moderation history must be retained';
            END IF;
            IF TG_OP = 'INSERT' THEN
                IF NEW.status <> 'pending' OR NEW.version <> 1 THEN
                    RAISE EXCEPTION 'New comments require premoderation';
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM editorial_publications p
                    JOIN editorial_live_translations t ON t.publication_id = p.id
                    WHERE p.id = NEW.publication_id AND t.language = NEW.language
                        AND t.version = p.published_version AND p.published_at IS NOT NULL
                        AND t.version = NEW.source_revision
                ) THEN RAISE EXCEPTION 'Comment requires a live article revision'; END IF;
                IF NEW.parent_id IS NOT NULL AND NOT EXISTS (
                    SELECT 1 FROM community_comments c WHERE c.id = NEW.parent_id
                        AND c.parent_id IS NULL AND c.status = 'approved'
                        AND c.version = NEW.parent_version
                ) THEN RAISE EXCEPTION 'Reply requires a current approved root'; END IF;
            ELSE
                IF (to_jsonb(NEW) - ARRAY['body','status','version','moderation_reason',
                    'moderated_by','moderated_at','updated_at']) IS DISTINCT FROM
                    (to_jsonb(OLD) - ARRAY['body','status','version','moderation_reason',
                    'moderated_by','moderated_at','updated_at']) THEN
                    RAISE EXCEPTION 'Comment origin is immutable';
                END IF;
                IF OLD.status = 'deleted' OR NEW.version <> OLD.version + 1 THEN
                    RAISE EXCEPTION 'Invalid comment revision';
                END IF;
                IF NEW.body IS DISTINCT FROM OLD.body AND NEW.status <> 'pending' THEN
                    RAISE EXCEPTION 'Edited comments require premoderation';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER guard_comment BEFORE INSERT OR UPDATE OR DELETE ON community_comments
        FOR EACH ROW EXECUTE FUNCTION community_guard_comment()
    """)
    op.execute("""
        CREATE FUNCTION community_guard_report() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Reports and moderation history must be retained';
            END IF;
            IF TG_OP = 'INSERT' THEN
                IF NEW.status <> 'open' OR NEW.version <> 1 OR NOT EXISTS (
                    SELECT 1 FROM community_comments c WHERE c.id = NEW.comment_id
                        AND c.version = NEW.comment_version AND c.status = 'approved'
                        AND c.author_id <> NEW.reported_by
                ) THEN RAISE EXCEPTION 'Report requires a current approved comment'; END IF;
            ELSE
                IF (to_jsonb(NEW) - ARRAY['status','version','resolved_by','resolved_at',
                    'resolution_reason','updated_at']) IS DISTINCT FROM
                    (to_jsonb(OLD) - ARRAY['status','version','resolved_by','resolved_at',
                    'resolution_reason','updated_at']) THEN
                    RAISE EXCEPTION 'Report source is immutable';
                END IF;
                IF OLD.status <> 'open' OR NEW.status NOT IN ('resolved','dismissed')
                    OR NEW.version <> OLD.version + 1 THEN
                    RAISE EXCEPTION 'Invalid report resolution';
                END IF;
                IF EXISTS (SELECT 1 FROM community_comments
                    WHERE id = NEW.comment_id AND author_id = NEW.resolved_by) THEN
                    RAISE EXCEPTION 'Comment authors cannot resolve reports about themselves';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER guard_report BEFORE INSERT OR UPDATE OR DELETE ON community_reports
        FOR EACH ROW EXECUTE FUNCTION community_guard_report()
    """)
    all_roles = ("reader", "reporter", "editor", "admin")
    staff = ("editor", "admin")
    connection = op.get_bind()
    for code, description, roles in (
        ("comments.create", "Commenter les publications", all_roles),
        ("comments.read_own", "Consulter ses commentaires", all_roles),
        ("comments.update_own", "Modifier ses commentaires", all_roles),
        ("comments.delete_own", "Retirer ses commentaires", all_roles),
        ("comments.report", "Signaler un commentaire", all_roles),
        ("comments.read_all", "Consulter la moderation et son audit", staff),
        ("comments.moderate", "Moderer les commentaires et signalements", staff),
    ):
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
                    "WHERE r.code = :role AND p.code = :code "
                    "ON CONFLICT (role_id, permission_id) DO NOTHING"
                ),
                {"role": role, "code": code},
            )


def upgrade() -> None:
    # ### commands auto generated by Alembic - please adjust! ###
    op.create_table(
        "community_comments",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("publication_id", sa.UUID(), nullable=False),
        sa.Column("source_revision", sa.Integer(), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False),
        sa.Column("parent_id", sa.UUID(), nullable=True),
        sa.Column("parent_version", sa.Integer(), nullable=True),
        sa.Column("author_id", sa.UUID(), nullable=False),
        sa.Column("author_display_name", sa.String(length=100), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("moderation_reason", sa.Text(), nullable=True),
        sa.Column("moderated_by", sa.UUID(), nullable=True),
        sa.Column("moderated_at", sa.DateTime(timezone=True), nullable=True),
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
            "(moderated_by IS NULL) = (moderated_at IS NULL) AND "
            "(status NOT IN ('approved','rejected','hidden') OR moderated_by IS NOT NULL)",
            name=op.f("ck_community_comments_moderation_pair"),
        ),
        sa.CheckConstraint(
            "language IN ('fr', 'ht', 'en')", name=op.f("ck_community_comments_language")
        ),
        sa.CheckConstraint(
            "status <> 'pending' OR (moderated_by IS NULL AND moderation_reason IS NULL)",
            name=op.f("ck_community_comments_pending_review"),
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'hidden', 'deleted')",
            name=op.f("ck_community_comments_status"),
        ),
        sa.CheckConstraint(
            "(parent_id IS NULL) = (parent_version IS NULL) AND "
            "(parent_id IS NULL OR (parent_id <> id AND parent_version > 0))",
            name=op.f("ck_community_comments_parent_pair"),
        ),
        sa.CheckConstraint(
            "length(trim(body)) BETWEEN 1 AND 5000", name=op.f("ck_community_comments_body_length")
        ),
        sa.CheckConstraint(
            "moderated_by IS NULL OR moderated_by <> author_id",
            name=op.f("ck_community_comments_independent_moderation"),
        ),
        sa.CheckConstraint(
            "version > 0 AND source_revision > 0",
            name=op.f("ck_community_comments_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["author_id"],
            ["users.id"],
            name=op.f("fk_community_comments_author_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["moderated_by"],
            ["users.id"],
            name=op.f("fk_community_comments_moderated_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id", "language", "parent_id"],
            [
                "community_comments.publication_id",
                "community_comments.language",
                "community_comments.id",
            ],
            name=op.f("fk_community_comments_publication_id_community_comments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id", "source_revision"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name=op.f("fk_community_comments_publication_id_editorial_revisions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id"],
            ["editorial_publications.id"],
            name=op.f("fk_community_comments_publication_id_editorial_publications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_comments")),
        sa.UniqueConstraint(
            "publication_id", "language", "id", name="uq_community_comments_parent_scope"
        ),
    )
    op.create_index(
        "ix_community_comments_author",
        "community_comments",
        ["author_id", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_community_comments_moderator", "community_comments", ["moderated_by"], unique=False
    )
    op.create_index(
        "ix_community_comments_parent",
        "community_comments",
        ["parent_id", "parent_version"],
        unique=False,
    )
    op.create_index(
        "ix_community_comments_public",
        "community_comments",
        ["publication_id", "language", "parent_id", "created_at", "id"],
        unique=False,
        postgresql_where=sa.text("status = 'approved'"),
    )
    op.create_index(
        "ix_community_comments_publication_revision",
        "community_comments",
        ["publication_id", "source_revision"],
        unique=False,
    )
    op.create_index(
        "ix_community_comments_queue",
        "community_comments",
        ["status", "created_at", "id"],
        unique=False,
    )
    op.create_table(
        "community_comment_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("comment_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('comment.created','comment.updated','comment.approved',"
            "'comment.rejected','comment.hidden','comment.deleted')",
            name=op.f("ck_community_comment_events_action"),
        ),
        sa.CheckConstraint(
            "version > 0", name=op.f("ck_community_comment_events_version_positive")
        ),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_community_comment_events_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["comment_id"],
            ["community_comments.id"],
            name=op.f("fk_community_comment_events_comment_id_community_comments"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_comment_events")),
        sa.UniqueConstraint("comment_id", "version", name="uq_community_comment_events_version"),
    )
    op.create_index(
        "ix_community_comment_events_actor", "community_comment_events", ["actor_id"], unique=False
    )
    op.create_table(
        "community_reports",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("comment_id", sa.UUID(), nullable=False),
        sa.Column("comment_version", sa.Integer(), nullable=False),
        sa.Column("reported_by", sa.UUID(), nullable=False),
        sa.Column("category", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="open", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("resolved_by", sa.UUID(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_reason", sa.Text(), nullable=True),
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
            "(status = 'open') = (resolved_by IS NULL) AND "
            "(resolved_by IS NULL) = (resolved_at IS NULL) AND "
            "(resolved_by IS NULL) = (resolution_reason IS NULL)",
            name=op.f("ck_community_reports_resolution_pair"),
        ),
        sa.CheckConstraint(
            "category IN ('spam','abuse','hate','off_topic','other')",
            name=op.f("ck_community_reports_category"),
        ),
        sa.CheckConstraint(
            "status IN ('open','resolved','dismissed')", name=op.f("ck_community_reports_status")
        ),
        sa.CheckConstraint(
            "length(trim(reason)) BETWEEN 1 AND 2000",
            name=op.f("ck_community_reports_reason_length"),
        ),
        sa.CheckConstraint(
            "resolved_by IS NULL OR resolved_by <> reported_by",
            name=op.f("ck_community_reports_independent_resolution"),
        ),
        sa.CheckConstraint(
            "version > 0 AND comment_version > 0",
            name=op.f("ck_community_reports_version_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["comment_id", "comment_version"],
            ["community_comment_events.comment_id", "community_comment_events.version"],
            name=op.f("fk_community_reports_comment_id_community_comment_events"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["comment_id"],
            ["community_comments.id"],
            name=op.f("fk_community_reports_comment_id_community_comments"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reported_by"],
            ["users.id"],
            name=op.f("fk_community_reports_reported_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["resolved_by"],
            ["users.id"],
            name=op.f("fk_community_reports_resolved_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_reports")),
        sa.UniqueConstraint(
            "comment_id",
            "comment_version",
            "reported_by",
            name="uq_community_reports_author_version",
        ),
    )
    op.create_index(
        "ix_community_reports_queue",
        "community_reports",
        ["status", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_community_reports_reporter",
        "community_reports",
        ["reported_by", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        "ix_community_reports_resolver", "community_reports", ["resolved_by"], unique=False
    )
    op.create_table(
        "community_report_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("report_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('report.created','report.resolved','report.dismissed')",
            name=op.f("ck_community_report_events_action"),
        ),
        sa.CheckConstraint("version > 0", name=op.f("ck_community_report_events_version_positive")),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_community_report_events_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["report_id"],
            ["community_reports.id"],
            name=op.f("fk_community_report_events_report_id_community_reports"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_community_report_events")),
        sa.UniqueConstraint("report_id", "version", name="uq_community_report_events_version"),
    )
    op.create_index(
        "ix_community_report_events_actor", "community_report_events", ["actor_id"], unique=False
    )
    op.create_foreign_key(
        "fk_community_comments_parent_revision",
        "community_comments",
        "community_comment_events",
        ["parent_id", "parent_version"],
        ["comment_id", "version"],
        ondelete="RESTRICT",
    )
    install_guards()


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM community_comments) "
            "OR EXISTS (SELECT 1 FROM community_reports)"
        )
    ):
        raise RuntimeError("Downgrade refused: comments and moderation history must be preserved.")
    op.drop_constraint(
        "fk_community_comments_parent_revision", "community_comments", type_="foreignkey"
    )
    op.drop_index("ix_community_report_events_actor", table_name="community_report_events")
    op.drop_table("community_report_events")
    op.drop_index("ix_community_reports_resolver", table_name="community_reports")
    op.drop_index("ix_community_reports_reporter", table_name="community_reports")
    op.drop_index("ix_community_reports_queue", table_name="community_reports")
    op.drop_table("community_reports")
    op.drop_index("ix_community_comment_events_actor", table_name="community_comment_events")
    op.drop_table("community_comment_events")
    op.drop_index("ix_community_comments_queue", table_name="community_comments")
    op.drop_index("ix_community_comments_publication_revision", table_name="community_comments")
    op.drop_index(
        "ix_community_comments_public",
        table_name="community_comments",
        postgresql_where=sa.text("status = 'approved'"),
    )
    op.drop_index("ix_community_comments_parent", table_name="community_comments")
    op.drop_index("ix_community_comments_moderator", table_name="community_comments")
    op.drop_index("ix_community_comments_author", table_name="community_comments")
    op.drop_table("community_comments")
    op.execute("DROP FUNCTION community_guard_report()")
    op.execute("DROP FUNCTION community_guard_comment()")
