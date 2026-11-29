"""Allow audited super-administrator self-review in database guards."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_super_admin_reviews"
down_revision: str | None = "0016_super_admin"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        CREATE FUNCTION souplas_is_super_admin(actor uuid) RETURNS boolean
        LANGUAGE sql STABLE AS $$
            SELECT EXISTS (
                SELECT 1 FROM users u
                JOIN user_roles ur ON ur.user_id = u.id AND ur.revoked_at IS NULL
                JOIN roles r ON r.id = ur.role_id AND r.code = 'super_admin'
                JOIN role_permissions rp ON rp.role_id = r.id
                JOIN permissions p ON p.id = rp.permission_id
                    AND p.code = 'super_admin.manage'
                WHERE u.id = actor AND u.status = 'active' AND u.deleted_at IS NULL
            )
        $$
    """)
    for table, name in (
        ("editorial_publications", "independent_approval"),
        ("newsletter_campaigns", "independent_release"),
        ("advertising_campaigns", "independent_activation"),
    ):
        op.drop_constraint(op.f(f"ck_{table}_{name}"), table, type_="check")
    op.execute("""
        CREATE FUNCTION souplas_guard_self_review() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_TABLE_NAME = 'editorial_publications' THEN
                IF NEW.status = 'approved' AND NEW.approved_by IS NOT NULL
                    AND (NEW.approved_by = NEW.created_by OR NEW.approved_by = NEW.submitted_by)
                    AND NOT souplas_is_super_admin(NEW.approved_by)
                THEN RAISE EXCEPTION 'Approval requires an independent reviewer'; END IF;
            ELSIF TG_TABLE_NAME = 'newsletter_campaigns' THEN
                IF NEW.status = 'queued' AND NEW.queued_by = NEW.created_by
                    AND NOT souplas_is_super_admin(NEW.queued_by)
                THEN RAISE EXCEPTION 'Release requires an independent reviewer'; END IF;
            ELSIF TG_TABLE_NAME = 'advertising_campaigns' THEN
                IF NEW.status = 'active' AND NEW.activated_by = NEW.created_by
                    AND NOT souplas_is_super_admin(NEW.activated_by)
                THEN RAISE EXCEPTION 'Activation requires an independent reviewer'; END IF;
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    for table in ("editorial_publications", "newsletter_campaigns", "advertising_campaigns"):
        op.execute(
            f"CREATE TRIGGER guard_super_admin_review BEFORE INSERT OR UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION souplas_guard_self_review()"
        )
    connection = op.get_bind()
    original = connection.scalar(
        sa.text("SELECT pg_get_functiondef('advertising_guard_campaign()'::regprocedure)")
    )
    assert isinstance(original, str)
    before = "IF NEW.status = 'active' AND EXISTS ("
    after = "IF NEW.status = 'active' AND NOT souplas_is_super_admin(NEW.activated_by) AND EXISTS ("
    if original.count(before) != 1:
        raise RuntimeError("Unexpected advertising guard definition")
    connection.execute(sa.text(original.replace(before, after)))


def downgrade() -> None:
    connection = op.get_bind()
    used = connection.scalar(sa.text("""
        SELECT EXISTS (
            SELECT 1 FROM editorial_events
                WHERE details->>'super_admin_override' = 'true'
            UNION ALL SELECT 1 FROM newsletter_campaign_events
                WHERE details->>'super_admin_override' = 'true'
            UNION ALL SELECT 1 FROM advertising_events
                WHERE details->>'super_admin_override' = 'true'
            UNION ALL SELECT 1 FROM editorial_publications
                WHERE approved_by = created_by OR approved_by = submitted_by
            UNION ALL SELECT 1 FROM newsletter_campaigns
                WHERE queued_by = created_by
            UNION ALL SELECT 1 FROM advertising_campaigns
                WHERE activated_by = created_by
        )
    """))
    if used:
        raise RuntimeError(
            "Downgrade refused: self-review and its audit history must be preserved."
        )
    original = connection.scalar(
        sa.text("SELECT pg_get_functiondef('advertising_guard_campaign()'::regprocedure)")
    )
    assert isinstance(original, str)
    before = "IF NEW.status = 'active' AND EXISTS ("
    after = "IF NEW.status = 'active' AND NOT souplas_is_super_admin(NEW.activated_by) AND EXISTS ("
    if original.count(after) != 1:
        raise RuntimeError("Unexpected advertising guard definition")
    connection.execute(sa.text(original.replace(after, before)))
    for table in ("editorial_publications", "newsletter_campaigns", "advertising_campaigns"):
        op.execute(f"DROP TRIGGER guard_super_admin_review ON {table}")
    op.execute("DROP FUNCTION souplas_guard_self_review()")
    op.create_check_constraint(
        op.f("ck_editorial_publications_independent_approval"),
        "editorial_publications",
        "approved_by IS NULL OR (approved_by <> created_by AND approved_by <> submitted_by)",
    )
    op.create_check_constraint(
        op.f("ck_newsletter_campaigns_independent_release"),
        "newsletter_campaigns",
        "queued_by IS NULL OR queued_by <> created_by",
    )
    op.create_check_constraint(
        op.f("ck_advertising_campaigns_independent_activation"),
        "advertising_campaigns",
        "activated_by IS NULL OR activated_by <> created_by",
    )
    op.execute("DROP FUNCTION souplas_is_super_admin(uuid)")
