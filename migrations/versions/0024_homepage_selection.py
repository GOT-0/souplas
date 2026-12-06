"""Persist the ordered editorial homepage selection."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision = "0024_homepage_selection"
down_revision = "0023_editorial_withdrawals"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_editorial_events_first_release",
        "editorial_events",
        ["publication_id", "occurred_at"],
        postgresql_where=sa.text("action = 'publication.published'"),
    )
    op.create_table(
        "editorial_homepage_selection",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("publication_ids", ARRAY(UUID(as_uuid=True)), nullable=False),
        sa.CheckConstraint("id = 1", name="singleton"),
        sa.CheckConstraint("version > 0", name="version_positive"),
        sa.CheckConstraint("cardinality(publication_ids) <= 3", name="max_three"),
    )
    op.execute("INSERT INTO editorial_homepage_selection VALUES (1, 1, '{}')")
    op.create_table(
        "editorial_homepage_selection_events",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "actor_id",
            UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("publication_ids", ARRAY(UUID(as_uuid=True)), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("version", name="uq_homepage_selection_event_version"),
    )
    op.execute("""
        CREATE FUNCTION editorial_homepage_event_immutable() RETURNS trigger
        LANGUAGE plpgsql AS $$ BEGIN
            RAISE EXCEPTION 'Homepage selection history is immutable';
        END; $$
    """)
    op.execute("""
        CREATE TRIGGER guard_homepage_selection_event BEFORE UPDATE OR DELETE
        ON editorial_homepage_selection_events FOR EACH ROW
        EXECUTE FUNCTION editorial_homepage_event_immutable()
    """)
    op.execute(
        """INSERT INTO permissions (code, description)
        VALUES ('homepage.manage', 'Gérer les titres de la une')
        ON CONFLICT (code) DO NOTHING"""
    )
    op.execute("""INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r CROSS JOIN permissions p
        WHERE r.code IN ('admin', 'super_admin') AND p.code = 'homepage.manage'
        ON CONFLICT DO NOTHING""")


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM editorial_homepage_selection_events)")
    ):
        raise RuntimeError("Downgrade refused to preserve homepage selection history")
    op.drop_table("editorial_homepage_selection_events")
    op.execute("DROP FUNCTION editorial_homepage_event_immutable()")
    op.drop_table("editorial_homepage_selection")
    op.drop_index("ix_editorial_events_first_release", table_name="editorial_events")
