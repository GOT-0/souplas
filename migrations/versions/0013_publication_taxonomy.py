"""Add geographic scope, editorial category and discoverable topics."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013_publication_taxonomy"
down_revision: str | None = "0012_auth_mail_delivery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("editorial_publications", sa.Column("geographic_scope", sa.String(10)))
    op.add_column("editorial_publications", sa.Column("category", sa.String(40)))
    op.add_column(
        "editorial_publications",
        sa.Column("topics", postgresql.ARRAY(sa.String(40)), nullable=False, server_default="{}"),
    )
    op.create_check_constraint(
        "taxonomy_scope_category",
        "editorial_publications",
        "(geographic_scope IS NULL AND category IS NULL) OR "
        "(geographic_scope = 'regional' AND category IS NOT NULL AND category IN "
        "('vie-locale', 'economie', 'societe', 'culture', 'sport', 'institutions')) OR "
        "(geographic_scope = 'national' AND category IS NOT NULL AND category IN "
        "('politique', 'economie', 'societe'))",
    )
    op.create_check_constraint(
        "taxonomy_topics",
        "editorial_publications",
        "topics <@ ARRAY['environnement', 'sante', 'education', "
        "'initiatives-citoyennes', 'faits-marquants']::varchar[] AND "
        "(geographic_scope IS NOT NULL OR cardinality(topics) = 0) AND "
        "(geographic_scope = 'national' OR NOT ('faits-marquants' = ANY(topics)))",
    )
    op.create_index(
        "ix_editorial_publications_scope_category",
        "editorial_publications",
        ["geographic_scope", "category"],
    )
    op.create_index(
        "ix_editorial_publications_topics",
        "editorial_publications",
        ["topics"],
        postgresql_using="gin",
    )
    op.drop_constraint(op.f("ck_editorial_events_action"), "editorial_events", type_="check")
    op.create_check_constraint(
        "action",
        "editorial_events",
        "action IN ('publication.created', 'taxonomy.updated', 'translation.added', "
        "'translation.updated', 'publication.restored', 'publication.submitted', "
        "'publication.approved', 'publication.changes_requested', 'publication.published', "
        "'publication.reopened', 'publication.withdrawn', 'media.attached', "
        "'media.updated', 'media.detached')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_editorial_events_action"), "editorial_events", type_="check")
    op.create_check_constraint(
        "action",
        "editorial_events",
        "action IN ('publication.created', 'translation.added', 'translation.updated', "
        "'publication.restored', 'publication.submitted', 'publication.approved', "
        "'publication.changes_requested', 'publication.published', 'publication.reopened', "
        "'publication.withdrawn', 'media.attached', 'media.updated', 'media.detached')",
    )
    op.drop_index(op.f("ix_editorial_publications_topics"), table_name="editorial_publications")
    op.drop_index(
        op.f("ix_editorial_publications_scope_category"), table_name="editorial_publications"
    )
    op.drop_constraint(
        op.f("ck_editorial_publications_taxonomy_topics"),
        "editorial_publications",
        type_="check",
    )
    op.drop_constraint(
        op.f("ck_editorial_publications_taxonomy_scope_category"),
        "editorial_publications",
        type_="check",
    )
    op.drop_column("editorial_publications", "topics")
    op.drop_column("editorial_publications", "category")
    op.drop_column("editorial_publications", "geographic_scope")
