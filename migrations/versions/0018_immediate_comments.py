"""Publish new comments immediately while retaining moderation history."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_immediate_comments"
down_revision: str | None = "0017_super_admin_reviews"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def install_guards(*, legacy: bool) -> None:
    status_rule = (
        "NEW.status <> 'pending'"
        if legacy
        else "NEW.status NOT IN ('pending','approved')"
    )
    report_identity = (
        "c.author_id <> NEW.reported_by" if legacy else
        "(NEW.reported_by IS NULL OR c.author_id IS NULL OR c.author_id <> NEW.reported_by) "
        "AND (NEW.guest_hash IS NULL OR c.guest_hash IS NULL OR c.guest_hash <> NEW.guest_hash)"
    )
    op.execute(f"""
        CREATE OR REPLACE FUNCTION community_guard_comment() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Comments and moderation history must be retained';
            END IF;
            IF TG_OP = 'INSERT' THEN
                IF {status_rule} OR NEW.version <> 1 THEN
                    RAISE EXCEPTION 'Invalid initial comment status';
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
                IF NEW.body IS DISTINCT FROM OLD.body AND {status_rule} THEN
                    RAISE EXCEPTION 'Invalid edited comment status';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute(f"""
        CREATE OR REPLACE FUNCTION community_guard_report() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Reports and moderation history must be retained';
            END IF;
            IF TG_OP = 'INSERT' THEN
                IF NEW.status <> 'open' OR NEW.version <> 1 OR NOT EXISTS (
                    SELECT 1 FROM community_comments c WHERE c.id = NEW.comment_id
                        AND c.version = NEW.comment_version AND c.status = 'approved'
                        AND {report_identity}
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


def upgrade() -> None:
    op.alter_column("community_comments", "status", server_default="approved")
    op.drop_constraint(
        op.f("ck_community_comments_moderation_pair"), "community_comments", type_="check"
    )
    op.create_check_constraint(
        "moderation_pair",
        "community_comments",
        "(moderated_by IS NULL) = (moderated_at IS NULL) "
        "AND (status NOT IN ('rejected','hidden') OR moderated_by IS NOT NULL)",
    )
    for table, actor, identity in (
        ("community_comments", "author_id", "author_identity"),
        ("community_comment_events", "actor_id", "actor_identity"),
        ("community_reports", "reported_by", "reporter_identity"),
        ("community_report_events", "actor_id", "actor_identity"),
    ):
        op.alter_column(table, actor, existing_type=sa.UUID(), nullable=True)
        op.add_column(table, sa.Column("guest_hash", sa.String(64), nullable=True))
        op.create_check_constraint(identity, table, f"({actor} IS NULL) <> (guest_hash IS NULL)")
    op.create_unique_constraint(
        "uq_community_reports_guest_version",
        "community_reports",
        ["comment_id", "comment_version", "guest_hash"],
    )
    op.create_table(
        "community_guest_likes",
        sa.Column(
            "publication_id",
            sa.UUID(),
            sa.ForeignKey("editorial_publications.id", ondelete="RESTRICT"),
            primary_key=True,
        ),
        sa.Column("guest_hash", sa.String(64), primary_key=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_community_guest_likes_active",
        "community_guest_likes",
        ["publication_id"],
        postgresql_where=sa.text("active"),
    )
    install_guards(legacy=False)


def downgrade() -> None:
    connection = op.get_bind()
    if any(
        connection.scalar(sa.text(f"SELECT 1 FROM {table} WHERE guest_hash IS NOT NULL LIMIT 1"))
        for table in (
            "community_comments",
            "community_comment_events",
            "community_reports",
            "community_report_events",
            "community_guest_likes",
        )
    ):
        raise RuntimeError(
            "Cannot downgrade while guest interactions exist; export or migrate them first."
        )
    if connection.scalar(
        sa.text(
            "SELECT 1 FROM community_comments "
            "WHERE status = 'approved' AND moderated_by IS NULL LIMIT 1"
        )
    ):
        raise RuntimeError(
            "Cannot downgrade while immediately published comments exist; "
            "export or migrate them first."
        )
    install_guards(legacy=True)
    op.drop_index("ix_community_guest_likes_active", table_name="community_guest_likes")
    op.drop_table("community_guest_likes")
    op.drop_constraint("uq_community_reports_guest_version", "community_reports", type_="unique")
    for table, actor, identity in (
        ("community_report_events", "actor_id", "actor_identity"),
        ("community_reports", "reported_by", "reporter_identity"),
        ("community_comment_events", "actor_id", "actor_identity"),
        ("community_comments", "author_id", "author_identity"),
    ):
        op.drop_constraint(op.f(f"ck_{table}_{identity}"), table, type_="check")
        op.drop_column(table, "guest_hash")
        op.alter_column(table, actor, existing_type=sa.UUID(), nullable=False)
    op.drop_constraint(
        op.f("ck_community_comments_moderation_pair"), "community_comments", type_="check"
    )
    op.create_check_constraint(
        "moderation_pair",
        "community_comments",
        "(moderated_by IS NULL) = (moderated_at IS NULL) "
        "AND (status NOT IN ('approved','rejected','hidden') OR moderated_by IS NOT NULL)",
    )
    op.alter_column("community_comments", "status", server_default="pending")
