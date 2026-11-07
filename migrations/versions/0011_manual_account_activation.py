"""Record operator approval separately from email verification.

Revision ID: 0011_manual_account_activation
Revises: 0010_operations
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_manual_account_activation"
down_revision: str | None = "0010_operations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("admin_approved_at", sa.DateTime(timezone=True)))
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "INSERT INTO permissions (code, description) VALUES "
            "('users.activate', 'Activer un compte en attente') "
            "ON CONFLICT (code) DO NOTHING"
        )
    )
    connection.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
            "WHERE r.code = 'admin' AND p.code = 'users.activate' "
            "ON CONFLICT (role_id, permission_id) DO NOTHING"
        )
    )


def downgrade() -> None:
    connection = op.get_bind()
    approved = connection.scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM users WHERE admin_approved_at IS NOT NULL)")
    )
    historical = connection.scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM auth_events WHERE action = 'auth.user_approved')")
    )
    if approved or historical:
        raise RuntimeError("Manual approval history must be retained")
    # Retain catalogue IDs and grants so an empty downgrade/re-upgrade is safe.
    op.drop_column("users", "admin_approved_at")
