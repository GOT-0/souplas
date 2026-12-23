"""Count public pages alongside article views without recording navigation URLs."""

import sqlalchemy as sa
from alembic import op

revision = "0025_public_page_audience"
down_revision = "0024_homepage_selection"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "analytics_coverage",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("page_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("id = 1", name="singleton"),
    )
    op.execute("INSERT INTO analytics_coverage (id, page_started_at) VALUES (1, now())")
    for table in ("analytics_receipts", "analytics_daily_counts"):
        op.add_column(table, sa.Column("page_type", sa.String(30), nullable=True))
        op.add_column(table, sa.Column("page_key", sa.String(80), nullable=True))
        op.drop_constraint(op.f(f"ck_{table}_target"), table, type_="check")
        op.create_check_constraint(
            "target",
            table,
            "(publication_id IS NOT NULL)::int + (advertisement_id IS NOT NULL)::int + "
            "(page_type IS NOT NULL)::int = 1 AND (page_type IS NULL) = (page_key IS NULL)",
        )
    op.drop_constraint(op.f("ck_analytics_receipts_source"), "analytics_receipts", type_="check")
    op.create_check_constraint(
        "source",
        "analytics_receipts",
        "language IN ('fr','ht','en') AND source_version >= 0 AND "
        "(page_type IS NULL OR source_version = 0)",
    )
    op.drop_constraint(op.f("ck_analytics_receipts_actions"), "analytics_receipts", type_="check")
    op.create_check_constraint(
        "actions", "analytics_receipts",
        "(NOT viewed OR publication_id IS NOT NULL OR page_type IS NOT NULL) AND "
        "(NOT impressed OR advertisement_id IS NOT NULL) AND (NOT clicked OR impressed)",
    )
    op.drop_constraint(
        op.f("ck_analytics_daily_counts_source_count"), "analytics_daily_counts", type_="check"
    )
    op.create_check_constraint(
        "source_count",
        "analytics_daily_counts",
        "language IN ('fr','ht','en') AND source_version >= 0 AND "
        "(page_type IS NULL OR source_version = 0) AND count > 0",
    )
    op.drop_constraint(
        op.f("ck_analytics_daily_counts_event"), "analytics_daily_counts", type_="check"
    )
    op.create_check_constraint(
        "event",
        "analytics_daily_counts",
        "(publication_id IS NOT NULL AND event = 'article.view') OR "
        "(advertisement_id IS NOT NULL AND event IN ('ad.impression','ad.click')) OR "
        "(page_type IS NOT NULL AND event = 'page.view')",
    )
    op.create_unique_constraint(
        "uq_analytics_daily_page",
        "analytics_daily_counts",
        ["day", "page_type", "page_key", "language", "event"],
    )
    op.create_index(
        "ix_analytics_daily_page_day", "analytics_daily_counts", ["day", "page_type", "page_key"]
    )
    op.create_index("ix_analytics_receipts_page", "analytics_receipts", ["page_type", "page_key"])
    op.execute(
        "CREATE INDEX ix_analytics_daily_views_day ON analytics_daily_counts "
        "(day, language, event) WHERE event IN ('page.view', 'article.view')"
    )


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text("SELECT EXISTS (SELECT 1 FROM analytics_daily_counts WHERE page_type IS NOT NULL)")
    ):
        raise RuntimeError("Downgrade refused to preserve public page audience")
    op.execute("DROP INDEX ix_analytics_daily_views_day")
    op.drop_index("ix_analytics_receipts_page", table_name="analytics_receipts")
    op.drop_index("ix_analytics_daily_page_day", table_name="analytics_daily_counts")
    op.drop_constraint("uq_analytics_daily_page", "analytics_daily_counts", type_="unique")
    op.drop_constraint(op.f("ck_analytics_receipts_source"), "analytics_receipts", type_="check")
    op.drop_constraint(op.f("ck_analytics_receipts_actions"), "analytics_receipts", type_="check")
    op.drop_constraint(
        op.f("ck_analytics_daily_counts_source_count"), "analytics_daily_counts", type_="check"
    )
    op.drop_constraint(
        op.f("ck_analytics_daily_counts_event"), "analytics_daily_counts", type_="check"
    )
    for table in ("analytics_receipts", "analytics_daily_counts"):
        op.drop_constraint(op.f(f"ck_{table}_target"), table, type_="check")
        op.drop_column(table, "page_key")
        op.drop_column(table, "page_type")
        op.create_check_constraint(
            "target", table, "(publication_id IS NULL) <> (advertisement_id IS NULL)"
        )
    op.create_check_constraint(
        "source", "analytics_receipts", "language IN ('fr','ht','en') AND source_version > 0"
    )
    op.create_check_constraint(
        "actions", "analytics_receipts",
        "(NOT viewed OR publication_id IS NOT NULL) AND "
        "(NOT impressed OR advertisement_id IS NOT NULL) AND (NOT clicked OR impressed)",
    )
    op.create_check_constraint(
        "source_count",
        "analytics_daily_counts",
        "language IN ('fr','ht','en') AND source_version > 0 AND count > 0",
    )
    op.create_check_constraint(
        "event",
        "analytics_daily_counts",
        "(publication_id IS NOT NULL AND event = 'article.view') OR "
        "(advertisement_id IS NOT NULL AND event IN ('ad.impression','ad.click'))",
    )
    op.drop_table("analytics_coverage")
