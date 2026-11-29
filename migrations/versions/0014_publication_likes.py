"""Persist one like per account and publication."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_publication_likes"
down_revision: str | None = "0013_publication_taxonomy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "community_publication_likes",
        sa.Column("publication_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.PrimaryKeyConstraint(
            "publication_id", "user_id", name=op.f("pk_community_publication_likes")
        ),
        sa.ForeignKeyConstraint(
            ["publication_id"],
            ["editorial_publications.id"],
            ondelete="RESTRICT",
            name="fk_community_likes_publication",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], ondelete="RESTRICT", name="fk_community_likes_user"
        ),
    )
    op.create_index(
        "ix_community_publication_likes_active",
        "community_publication_likes",
        ["publication_id"],
        postgresql_where=sa.text("active"),
    )
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "INSERT INTO permissions (code, description) VALUES (:code, :description) "
            "ON CONFLICT (code) DO NOTHING"
        ),
        {"code": "publications.like", "description": "Aimer les publications"},
    )
    for role in ("reader", "reporter", "editor", "admin"):
        connection.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id) "
                "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
                "WHERE r.code = :role AND p.code = :code "
                "ON CONFLICT (role_id, permission_id) DO NOTHING"
            ),
            {"role": role, "code": "publications.like"},
        )


def downgrade() -> None:
    op.execute(
        "DELETE FROM role_permissions WHERE permission_id IN "
        "(SELECT id FROM permissions WHERE code = 'publications.like')"
    )
    op.execute("DELETE FROM permissions WHERE code = 'publications.like'")
    op.drop_index("ix_community_publication_likes_active", table_name="community_publication_likes")
    op.drop_table("community_publication_likes")
