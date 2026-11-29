"""Associate authentication mail with its action and fence worker retries."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_auth_mail_delivery"
down_revision: str | None = "0011_manual_account_activation"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("auth_mail_outbox", sa.Column("action_token_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "fk_auth_mail_action",
        "auth_mail_outbox",
        "auth_action_tokens",
        ["action_token_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.add_column("auth_mail_outbox", sa.Column("lease_id", sa.UUID(), nullable=True))
    op.add_column(
        "auth_mail_outbox",
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.alter_column("auth_mail_outbox", "next_attempt_at", server_default=None)
    # Existing pending messages retain their ciphertext and expiration. Their
    # action_token_id remains NULL because the action cannot be recovered from
    # encrypted mail in a migration without the operator's encryption key.


def downgrade() -> None:
    op.drop_column("auth_mail_outbox", "next_attempt_at")
    op.drop_column("auth_mail_outbox", "lease_id")
    op.drop_constraint("fk_auth_mail_action", "auth_mail_outbox", type_="foreignkey")
    op.drop_column("auth_mail_outbox", "action_token_id")
