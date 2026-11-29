"""Merge public rubric categories and publication likes."""

from collections.abc import Sequence

revision: str = "0015_merge_rubrics_likes"
down_revision: tuple[str, str] = (
    "0013_public_rubric_categories",
    "0014_publication_likes",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
