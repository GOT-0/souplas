"""Restrict editorial review, publication and withdrawal to their designated roles."""

from collections.abc import Sequence

from alembic import op

revision: str = "0022_editorial_release_grants"
down_revision: str | None = "0021_direct_article_drafts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
        DELETE FROM role_permissions rp USING roles r, permissions p
        WHERE rp.role_id = r.id AND rp.permission_id = p.id AND (
            (r.code = 'editor' AND p.code = 'publications.review') OR
            (r.code = 'admin' AND p.code IN ('publications.publish', 'publications.withdraw'))
        )
    """)


def downgrade() -> None:
    # Rolling back the schema must not reinstate sensitive grants automatically.
    pass
