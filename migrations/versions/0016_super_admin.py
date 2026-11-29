"""Add the super administrator role and its explicit permission grants."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016_super_admin"
down_revision: str | None = "0015_merge_rubrics_likes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "INSERT INTO permissions (code, description) "
            "VALUES ('super_admin.manage', 'Attribuer le role super administrateur') "
            "ON CONFLICT (code) DO NOTHING"
        )
    )
    connection.execute(
        sa.text(
            "INSERT INTO roles (code, name, description, priority, is_system) "
            "VALUES ('super_admin', 'Super administrateur', "
            "'Administration complete avec validation personnelle auditee', 1000, true) "
            "ON CONFLICT (code) DO NOTHING"
        )
    )
    connection.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT r.id, p.id FROM roles AS r CROSS JOIN permissions AS p "
            "WHERE r.code = 'super_admin' "
            "ON CONFLICT (role_id, permission_id) DO NOTHING"
        )
    )


def downgrade() -> None:
    # Preserve assignments and their audit history, including after a rollback.
    pass
