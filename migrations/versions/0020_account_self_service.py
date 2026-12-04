"""Add account settings, avatar metadata and verified email changes."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import CITEXT

revision: str = "0020_account_self_service"
down_revision: str | None = "0019_geographic_classification"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("deletion_requested_at", sa.DateTime(timezone=True)))
    op.add_column(
        "user_profiles",
        sa.Column(
            "notification_email_enabled", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
    )
    op.add_column("user_profiles", sa.Column("avatar_key", sa.String(40)))
    op.add_column("user_profiles", sa.Column("avatar_sha256", sa.String(64)))
    op.add_column("user_profiles", sa.Column("avatar_size_bytes", sa.Integer()))
    op.add_column("auth_action_tokens", sa.Column("target_email", CITEXT()))
    op.drop_constraint(op.f("ck_auth_action_tokens_purpose"), "auth_action_tokens", type_="check")
    op.create_check_constraint(
        "purpose",
        "auth_action_tokens",
        "purpose IN ('verify_email', 'reset_password', 'change_email')",
    )
    op.create_check_constraint(
        "target_email",
        "auth_action_tokens",
        "(purpose = 'change_email') = (target_email IS NOT NULL)",
    )


def downgrade() -> None:
    connection = op.get_bind()
    if connection.scalar(
        sa.text("SELECT 1 FROM auth_action_tokens WHERE purpose = 'change_email' LIMIT 1")
    ):
        raise RuntimeError("Cannot downgrade after email changes have been requested.")
    op.drop_constraint(
        op.f("ck_auth_action_tokens_target_email"), "auth_action_tokens", type_="check"
    )
    op.drop_constraint(op.f("ck_auth_action_tokens_purpose"), "auth_action_tokens", type_="check")
    op.create_check_constraint(
        "purpose", "auth_action_tokens", "purpose IN ('verify_email', 'reset_password')"
    )
    op.drop_column("auth_action_tokens", "target_email")
    for name in ("avatar_size_bytes", "avatar_sha256", "avatar_key", "notification_email_enabled"):
        op.drop_column("user_profiles", name)
    op.drop_column("users", "deletion_requested_at")
