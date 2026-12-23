"""Receive private reader messages and retain their processing history."""

import sqlalchemy as sa
from alembic import op

revision = "0030_editorial_contact"
down_revision = "0029_rich_text_references"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "contact_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column(
            "publication_id",
            sa.Uuid(),
            sa.ForeignKey("editorial_publications.id", ondelete="RESTRICT"),
        ),
        sa.Column("payload_ciphertext", sa.Text(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True)),
        sa.Column("processed_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.CheckConstraint("language IN ('fr','ht','en')", name="language"),
        sa.CheckConstraint("version >= 1", name="version"),
        sa.CheckConstraint(
            "(status='new' AND processed_at IS NULL AND processed_by IS NULL) OR "
            "(status='processed' AND processed_at IS NOT NULL AND processed_by IS NOT NULL)",
            name="status",
        ),
    )
    op.create_index("ix_contact_queue", "contact_messages", ["status", "created_at", "id"])
    op.create_table(
        "contact_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "message_id",
            sa.Uuid(),
            sa.ForeignKey("contact_messages.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("actor_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(30), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("message_id", "version", name="uq_contact_event_version"),
    )
    op.create_index("ix_contact_events_audit_time", "contact_events", ["occurred_at", "id"])
    op.execute("""
        CREATE FUNCTION contact_guard_message() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                RAISE EXCEPTION 'Contact history must be retained';
            END IF;
            IF TG_OP = 'INSERT' THEN
                IF NEW.status <> 'new' OR NEW.version <> 1 THEN
                    RAISE EXCEPTION 'Contact must start new at version one';
                END IF;
            ELSIF ROW(NEW.id,NEW.language,NEW.publication_id,NEW.payload_ciphertext,NEW.created_at)
                IS DISTINCT FROM
                ROW(OLD.id,OLD.language,OLD.publication_id,OLD.payload_ciphertext,OLD.created_at)
                OR NEW.version <> OLD.version + 1 OR NEW.status = OLD.status THEN
                RAISE EXCEPTION 'Contact content is immutable; transitions require a new version';
            END IF;
            RETURN NEW;
        END; $$
    """)
    op.execute("""
        CREATE TRIGGER guard_contact_message BEFORE INSERT OR UPDATE OR DELETE
        ON contact_messages FOR EACH ROW EXECUTE FUNCTION contact_guard_message()
    """)
    op.execute("""
        CREATE FUNCTION contact_guard_event() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Contact events are immutable';
        END; $$
    """)
    op.execute("""
        CREATE TRIGGER guard_contact_event BEFORE UPDATE OR DELETE ON contact_events
        FOR EACH ROW EXECUTE FUNCTION contact_guard_event()
    """)
    op.execute("""
        INSERT INTO permissions(code,description) VALUES
        ('contact.read','Consulter les messages privés adressés à la rédaction'),
        ('contact.manage','Traiter et rouvrir les messages de la rédaction')
        ON CONFLICT (code) DO NOTHING
    """)
    op.execute("""
        INSERT INTO role_permissions(role_id,permission_id)
        SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
        WHERE r.code IN ('admin','super_admin') AND p.code IN ('contact.read','contact.manage')
        ON CONFLICT DO NOTHING
    """)


def downgrade() -> None:
    raise RuntimeError("Private contact messages and their history must not be discarded")
