"""Record editorial withdrawal requests and their final decisions."""

import sqlalchemy as sa
from alembic import op

revision = "0023_editorial_withdrawals"
down_revision = "0022_editorial_release_grants"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "editorial_withdrawal_requests",
        sa.Column("publication_id", sa.Uuid(), primary_key=True),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("public_version", sa.Integer(), nullable=False),
        sa.Column(
            "requested_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("decided_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("decision_reason", sa.Text()),
        sa.Column("decision_public_version", sa.Integer()),
        sa.ForeignKeyConstraint(
            ["publication_id", "public_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name="fk_withdrawal_requested_revision",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["publication_id", "decision_public_version"],
            ["editorial_revisions.publication_id", "editorial_revisions.version"],
            name="fk_withdrawal_decided_revision",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("length(trim(reason)) BETWEEN 1 AND 2000", name="reason"),
        sa.CheckConstraint(
            "(status = 'pending' AND decided_by IS NULL AND decided_at IS NULL AND "
            "decision_reason IS NULL AND decision_public_version IS NULL) OR "
            "(status IN ('accepted','refused') AND decided_by IS NOT NULL AND decided_at "
            "IS NOT NULL AND decision_public_version IS NOT NULL AND decision_reason IS NOT NULL "
            "AND length(trim(decision_reason)) BETWEEN 1 AND 2000)",
            name="decision",
        ),
    )
    op.create_index(
        "uq_withdrawal_pending",
        "editorial_withdrawal_requests",
        ["publication_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "ix_withdrawal_status_time", "editorial_withdrawal_requests", ["status", "requested_at"]
    )
    op.execute("""
        CREATE FUNCTION editorial_guard_withdrawal_request() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF NEW.status <> 'pending' OR NOT EXISTS (
                    SELECT 1 FROM editorial_publications p WHERE p.id = NEW.publication_id
                    AND p.published_version = NEW.public_version
                ) THEN
                    RAISE EXCEPTION 'Request must target a live revision and start pending';
                END IF;
                RETURN NEW;
            END IF;
            IF TG_OP = 'DELETE' OR OLD.status <> 'pending' OR NEW.status = 'pending' OR
                ROW(NEW.publication_id, NEW.id, NEW.public_version, NEW.requested_by,
                    NEW.requested_at, NEW.reason) IS DISTINCT FROM
                ROW(OLD.publication_id, OLD.id, OLD.public_version, OLD.requested_by,
                    OLD.requested_at, OLD.reason) THEN
                RAISE EXCEPTION 'Withdrawal request history is immutable';
            END IF;
            IF NOT souplas_is_super_admin(NEW.decided_by) THEN
                RAISE EXCEPTION 'Withdrawal decision requires a super admin';
            END IF;
            RETURN NEW;
        END; $$
    """)
    op.execute("""
        CREATE TRIGGER guard_withdrawal_request BEFORE INSERT OR UPDATE OR DELETE
        ON editorial_withdrawal_requests FOR EACH ROW
        EXECUTE FUNCTION editorial_guard_withdrawal_request()
    """)
    op.execute("""
        INSERT INTO permissions (code, description)
        VALUES ('publications.request_withdrawal', 'Demander et suivre le retrait d’un article')
        ON CONFLICT (code) DO NOTHING
    """)
    op.execute("""
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r CROSS JOIN permissions p
        WHERE r.code IN ('admin','super_admin') AND p.code = 'publications.request_withdrawal'
        ON CONFLICT DO NOTHING
    """)


def downgrade() -> None:
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM editorial_withdrawal_requests)")):
        raise RuntimeError("Downgrade refused to preserve withdrawal history")
    op.drop_table("editorial_withdrawal_requests")
    op.execute("DROP FUNCTION editorial_guard_withdrawal_request()")
