"""Allow a publication to be drafted without a reporting origin."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021_direct_article_drafts"
down_revision: str | None = "0020_account_self_service"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _origin_guard(*, allow_direct: bool) -> None:
    report_required = "NEW.source_report_id IS NOT NULL AND " if allow_direct else ""
    op.execute(f"""
        CREATE OR REPLACE FUNCTION editorial_guard_origin() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'INSERT' THEN
                IF {report_required}NOT EXISTS (
                    SELECT 1 FROM reporting_reports r JOIN reporting_revisions v
                        ON v.report_id = r.id AND v.version = r.version
                    WHERE r.id = NEW.source_report_id AND r.version = NEW.source_report_version
                        AND r.status = 'accepted' AND v.snapshot->>'status' = 'accepted'
                ) THEN
                    RAISE EXCEPTION 'Publication requires an accepted report revision';
                END IF;
            ELSIF NEW.source_report_id IS DISTINCT FROM OLD.source_report_id
                OR NEW.source_report_version IS DISTINCT FROM OLD.source_report_version
                OR NEW.created_by IS DISTINCT FROM OLD.created_by
                OR NEW.original_language IS DISTINCT FROM OLD.original_language
                OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
                RAISE EXCEPTION 'Publication origin is immutable';
            END IF;
            RETURN NEW;
        END;
        $$;
    """)


def upgrade() -> None:
    op.alter_column("editorial_publications", "source_report_id", nullable=True)
    op.alter_column("editorial_publications", "source_report_version", nullable=True)
    op.create_check_constraint(
        op.f("ck_editorial_publications_source_report_pair"),
        "editorial_publications",
        "(source_report_id IS NULL) = (source_report_version IS NULL)",
    )
    _origin_guard(allow_direct=True)


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM editorial_publications WHERE source_report_id IS NULL)"
        )
    ):
        raise RuntimeError(
            "Downgrade refused: direct articles and their history must be preserved."
        )
    _origin_guard(allow_direct=False)
    op.alter_column("editorial_publications", "source_report_id", nullable=False)
    op.alter_column("editorial_publications", "source_report_version", nullable=False)
    op.drop_constraint(
        op.f("ck_editorial_publications_source_report_pair"),
        "editorial_publications",
        type_="check",
    )
