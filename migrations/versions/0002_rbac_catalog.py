"""Seed the initial identity permission catalogue without replacing existing data.

Revision ID: 0002_rbac_catalog
Revises: 0001_identity_rbac
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_rbac_catalog"
down_revision: str | None = "0001_identity_rbac"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PERMISSIONS = (
    ("profile.read_own", "Consulter son propre profil"),
    ("profile.update_own", "Modifier son propre profil"),
    ("users.read", "Consulter les comptes utilisateurs"),
    ("roles.read", "Consulter les roles"),
    ("roles.assign", "Attribuer un role a un utilisateur"),
    ("roles.revoke", "Revoquer un role utilisateur"),
    ("permissions.read", "Consulter les permissions"),
)
ROLES = (
    ("reader", "Lecteur", 10),
    ("reporter", "Reporter", 20),
    ("editor", "Editeur", 30),
    ("admin", "Administrateur", 100),
)


def upgrade() -> None:
    connection = op.get_bind()
    for code, description in PERMISSIONS:
        connection.execute(
            sa.text(
                "INSERT INTO permissions (code, description) VALUES (:code, :description) "
                "ON CONFLICT (code) DO NOTHING"
            ),
            {"code": code, "description": description},
        )
    for code, name, priority in ROLES:
        connection.execute(
            sa.text(
                "INSERT INTO roles (code, name, priority, is_system) "
                "VALUES (:code, :name, :priority, true) ON CONFLICT (code) DO NOTHING"
            ),
            {"code": code, "name": name, "priority": priority},
        )
        grants = PERMISSIONS if code == "admin" else PERMISSIONS[:2]
        for permission, _ in grants:
            connection.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
                    "WHERE r.code = :role AND p.code = :permission "
                    "ON CONFLICT (role_id, permission_id) DO NOTHING"
                ),
                {"role": code, "permission": permission},
            )


def downgrade() -> None:
    # Preserve the catalogue and assignments: removing permissions during a rollback
    # could destroy existing grants. Re-upgrading is safe through ON CONFLICT.
    pass
