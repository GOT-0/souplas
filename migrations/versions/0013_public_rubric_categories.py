"""Add categories used by the public editorial rubrics."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_public_rubric_categories"
down_revision: str | None = "0013_publication_taxonomy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_CONSTRAINT = (
    "(geographic_scope IS NULL AND category IS NULL) OR "
    "(geographic_scope = 'regional' AND category IS NOT NULL AND category IN "
    "('vie-locale', 'economie', 'societe', 'culture', 'sport', 'institutions')) OR "
    "(geographic_scope = 'national' AND category IS NOT NULL AND category IN "
    "('politique', 'economie', 'societe'))"
)
NEW_CONSTRAINT = (
    "(geographic_scope IS NULL AND category IS NULL) OR "
    "(geographic_scope = 'regional' AND category IS NOT NULL AND category IN "
    "('vie-locale', 'economie', 'societe', 'culture', 'sport', 'institutions')) OR "
    "(geographic_scope = 'national' AND category IS NOT NULL AND category IN "
    "('politique', 'economie', 'societe', 'editorial', 'geopolitique', "
    "'technologie-numerique', 'justice-securite', 'sciences-recherche'))"
)
NEW_CATEGORIES = (
    "'editorial', 'geopolitique', 'technologie-numerique', "
    "'justice-securite', 'sciences-recherche'"
)


def upgrade() -> None:
    op.drop_constraint(
        op.f("ck_editorial_publications_taxonomy_scope_category"),
        "editorial_publications",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_editorial_publications_taxonomy_scope_category"),
        "editorial_publications",
        NEW_CONSTRAINT,
    )


def downgrade() -> None:
    connection = op.get_bind()
    has_new_categories = connection.scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM editorial_publications "
            f"WHERE category IN ({NEW_CATEGORIES})) OR EXISTS ("
            "SELECT 1 FROM editorial_revisions "
            f"WHERE snapshot->>'category' IN ({NEW_CATEGORIES}))"
        )
    )
    if has_new_categories:
        raise RuntimeError("Downgrade refused: public rubric classifications must be preserved.")

    op.drop_constraint(
        op.f("ck_editorial_publications_taxonomy_scope_category"),
        "editorial_publications",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_editorial_publications_taxonomy_scope_category"),
        "editorial_publications",
        OLD_CONSTRAINT,
    )
