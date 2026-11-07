"""Private media library and versioned editorial attachments

Revision ID: 0007_media
Revises: 0006_editorial_workflow
Create Date: 2026-10-07 13:46:57.527291
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_media"
down_revision: str | None = "0006_editorial_workflow"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WORKFLOW_ACTIONS = (
    "'publication.created', 'translation.added', 'translation.updated', 'publication.restored', "
    "'publication.submitted', 'publication.approved', 'publication.changes_requested', "
    "'publication.published', 'publication.reopened', 'publication.withdrawn'"
)


def install_guards() -> None:
    op.drop_constraint(op.f("ck_editorial_events_action"), "editorial_events", type_="check")
    op.create_check_constraint(
        op.f("ck_editorial_events_action"),
        "editorial_events",
        f"action IN ({WORKFLOW_ACTIONS}, 'media.attached', 'media.updated', 'media.detached')",
    )
    op.execute("""
        CREATE TRIGGER keep_history BEFORE UPDATE OR DELETE ON media_events
        FOR EACH ROW EXECUTE FUNCTION editorial_keep_history()
    """)
    op.execute("""
        CREATE FUNCTION media_guard_asset() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Media files and history must be retained';
            END IF;
            IF (to_jsonb(NEW) - ARRAY['status','version','archived_by','archived_at','updated_at'])
                IS DISTINCT FROM
                (to_jsonb(OLD) - ARRAY['status','version','archived_by','archived_at','updated_at'])
            THEN
                RAISE EXCEPTION 'Media content and credits are immutable';
            END IF;
            IF NEW.status IS DISTINCT FROM OLD.status THEN
                IF OLD.status <> 'active' OR NEW.status <> 'archived'
                    OR NEW.version <> OLD.version + 1 THEN
                    RAISE EXCEPTION 'Invalid media archive transition';
                END IF;
                IF EXISTS (SELECT 1 FROM editorial_media WHERE media_id = OLD.id)
                    OR EXISTS (SELECT 1 FROM editorial_live_media WHERE media_id = OLD.id) THEN
                    RAISE EXCEPTION 'Referenced media cannot be archived';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER guard_asset BEFORE UPDATE OR DELETE ON media_assets
        FOR EACH ROW EXECUTE FUNCTION media_guard_asset()
    """)
    op.execute("""
        CREATE FUNCTION media_guard_attachment() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM media_assets WHERE id = NEW.media_id AND status = 'active')
            THEN RAISE EXCEPTION 'Attachment requires an active media'; END IF;
            IF TG_TABLE_NAME = 'editorial_live_media' THEN
                IF NOT EXISTS (
                    SELECT 1 FROM editorial_revisions r,
                        LATERAL jsonb_array_elements(r.snapshot->'media') m
                    WHERE r.publication_id = NEW.publication_id AND r.version = NEW.version
                        AND r.snapshot->>'status' = 'approved'
                        AND m->>'media_id' = NEW.media_id::text AND m->>'language' = NEW.language
                        AND m->>'position' = NEW.position::text
                        AND m->>'is_cover' = NEW.is_cover::text
                        AND m->>'alt_text' = NEW.alt_text
                        AND (m->>'caption') IS NOT DISTINCT FROM NEW.caption
                ) THEN RAISE EXCEPTION 'Live media must match an approved revision'; END IF;
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    for table in ("editorial_media", "editorial_live_media"):
        op.execute(
            sa.text(
                f"CREATE TRIGGER guard_attachment BEFORE INSERT OR UPDATE ON {table} "
                "FOR EACH ROW EXECUTE FUNCTION media_guard_attachment()"
            )
        )
    connection = op.get_bind()
    for code, description, roles in (
        ("media.upload", "Importer des images", ("reporter", "editor", "admin")),
        ("media.read_own", "Consulter ses propres images", ("reporter", "editor", "admin")),
        ("media.read_all", "Consulter la bibliotheque complete", ("editor", "admin")),
        ("media.archive", "Archiver les medias inutilises", ("admin",)),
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
        "media_assets",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("uploaded_by", sa.UUID(), nullable=False),
        sa.Column("storage_key", sa.String(length=50), nullable=False),
        sa.Column("content_type", sa.String(length=30), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("credit", sa.String(length=300), nullable=False),
        sa.Column("license", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("archived_by", sa.UUID(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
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
            "(status = 'archived') = (archived_at IS NOT NULL) "
            "AND (archived_at IS NULL) = (archived_by IS NULL)",
            name=op.f("ck_media_assets_archive_pair"),
        ),
        sa.CheckConstraint(
            "content_type IN ('image/jpeg', 'image/png', 'image/webp')",
            name=op.f("ck_media_assets_content_type"),
        ),
        sa.CheckConstraint("status IN ('active', 'archived')", name=op.f("ck_media_assets_status")),
        sa.CheckConstraint(
            "width > 0 AND height > 0 AND size_bytes > 0 AND version > 0",
            name=op.f("ck_media_assets_positive_values"),
        ),
        sa.ForeignKeyConstraint(
            ["archived_by"],
            ["users.id"],
            name=op.f("fk_media_assets_archived_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"],
            ["users.id"],
            name=op.f("fk_media_assets_uploaded_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_assets")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_media_assets_storage_key")),
    )
    op.create_index("ix_media_assets_archived_by", "media_assets", ["archived_by"], unique=False)
    op.create_index("ix_media_assets_created", "media_assets", ["created_at", "id"], unique=False)
    op.create_index("ix_media_assets_uploaded_by", "media_assets", ["uploaded_by"], unique=False)
    op.create_table(
        "media_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("media_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("action", sa.String(length=30), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('media.uploaded', 'media.archived')", name=op.f("ck_media_events_action")
        ),
        sa.CheckConstraint("version > 0", name=op.f("ck_media_events_version_positive")),
        sa.ForeignKeyConstraint(
            ["actor_id"],
            ["users.id"],
            name=op.f("fk_media_events_actor_id_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["media_id"],
            ["media_assets.id"],
            name=op.f("fk_media_events_media_id_media_assets"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_events")),
        sa.UniqueConstraint("media_id", "version", name="uq_media_events_version"),
    )
    op.create_index("ix_media_events_actor_id", "media_events", ["actor_id"], unique=False)
    op.create_table(
        "editorial_media",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("publication_id", sa.UUID(), nullable=False),
        sa.Column("media_id", sa.UUID(), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_cover", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("alt_text", sa.String(length=1000), nullable=False),
        sa.Column("caption", sa.Text(), nullable=True),
        sa.CheckConstraint("length(trim(alt_text)) > 0", name=op.f("ck_editorial_media_alt_text")),
        sa.CheckConstraint(
            "position >= 0 AND position < 20", name=op.f("ck_editorial_media_position")
        ),
        sa.ForeignKeyConstraint(
            ["media_id"],
            ["media_assets.id"],
            name=op.f("fk_editorial_media_media_id_media_assets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id", "language"],
            ["editorial_translations.publication_id", "editorial_translations.language"],
            name=op.f("fk_editorial_media_publication_id_editorial_translations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id"],
            ["editorial_publications.id"],
            name=op.f("fk_editorial_media_publication_id_editorial_publications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_editorial_media")),
        sa.UniqueConstraint(
            "publication_id", "language", "media_id", name="uq_editorial_media_asset"
        ),
        sa.UniqueConstraint(
            "publication_id", "language", "position", name="uq_editorial_media_position"
        ),
    )
    op.create_index("ix_editorial_media_media_id", "editorial_media", ["media_id"], unique=False)
    op.create_index(
        "uq_editorial_media_cover",
        "editorial_media",
        ["publication_id", "language"],
        unique=True,
        postgresql_where=sa.text("is_cover"),
    )
    op.create_table(
        "editorial_live_media",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("publication_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("media_id", sa.UUID(), nullable=False),
        sa.Column("language", sa.String(length=5), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_cover", sa.Boolean(), nullable=False),
        sa.Column("alt_text", sa.String(length=1000), nullable=False),
        sa.Column("caption", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "length(trim(alt_text)) > 0", name=op.f("ck_editorial_live_media_alt_text")
        ),
        sa.CheckConstraint(
            "position >= 0 AND position < 20 AND version > 0",
            name=op.f("ck_editorial_live_media_positive_values"),
        ),
        sa.ForeignKeyConstraint(
            ["media_id"],
            ["media_assets.id"],
            name=op.f("fk_editorial_live_media_media_id_media_assets"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id", "language"],
            ["editorial_live_translations.publication_id", "editorial_live_translations.language"],
            name=op.f("fk_editorial_live_media_publication_id_editorial_live_translations"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id", "version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name=op.f("fk_editorial_live_media_publication_id_editorial_revisions"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id"],
            ["editorial_publications.id"],
            name=op.f("fk_editorial_live_media_publication_id_editorial_publications"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_editorial_live_media")),
        sa.UniqueConstraint(
            "publication_id", "language", "media_id", name="uq_editorial_live_media_asset"
        ),
        sa.UniqueConstraint(
            "publication_id", "language", "position", name="uq_editorial_live_media_position"
        ),
    )
    op.create_index(
        "ix_editorial_live_media_media_id", "editorial_live_media", ["media_id"], unique=False
    )
    install_guards()


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM media_assets)")):
        raise RuntimeError(
            "Downgrade refused: media files and editorial history must be preserved."
        )
    op.drop_constraint(op.f("ck_editorial_events_action"), "editorial_events", type_="check")
    op.create_check_constraint(
        op.f("ck_editorial_events_action"), "editorial_events", f"action IN ({WORKFLOW_ACTIONS})"
    )
    # ### commands auto generated by Alembic - please adjust! ###
    op.drop_index("ix_editorial_live_media_media_id", table_name="editorial_live_media")
    op.drop_table("editorial_live_media")
    op.drop_index(
        "uq_editorial_media_cover",
        table_name="editorial_media",
        postgresql_where=sa.text("is_cover"),
    )
    op.drop_index("ix_editorial_media_media_id", table_name="editorial_media")
    op.drop_table("editorial_media")
    op.drop_index("ix_media_events_actor_id", table_name="media_events")
    op.drop_table("media_events")
    op.drop_index("ix_media_assets_uploaded_by", table_name="media_assets")
    op.drop_index("ix_media_assets_created", table_name="media_assets")
    op.drop_index("ix_media_assets_archived_by", table_name="media_assets")
    op.drop_table("media_assets")
    op.execute("DROP FUNCTION media_guard_attachment()")
    op.execute("DROP FUNCTION media_guard_asset()")
    # ### end Alembic commands ###
