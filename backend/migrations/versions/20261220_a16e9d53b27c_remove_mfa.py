"""remove admin MFA

Revision ID: a16e9d53b27c
Revises: c37ff0ff95f2
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a16e9d53b27c"
down_revision: str | None = "c37ff0ff95f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DELETE FROM auth_challenges WHERE kind = 'MFA'")
    op.drop_constraint(op.f("ck_auth_challenges_kind_valid"), "auth_challenges", type_="check")
    op.drop_column("auth_challenges", "mfa_state")
    op.create_check_constraint(op.f("ck_auth_challenges_kind_valid"), "auth_challenges", "kind = 'OTP_LOGIN'")

    op.drop_table("mfa_recovery_codes")
    op.drop_table("user_mfa")

    op.execute(
        "DELETE FROM role_permissions WHERE permission_id IN "
        "(SELECT id FROM permissions WHERE code IN ('users:read', 'users:mfa_reset'))"
    )
    op.execute("DELETE FROM permissions WHERE code IN ('users:read', 'users:mfa_reset')")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_auth_challenges_kind_valid"), "auth_challenges", type_="check")
    op.add_column("auth_challenges", sa.Column("mfa_state", sa.String(length=10), nullable=True))
    op.create_check_constraint(op.f("ck_auth_challenges_kind_valid"), "auth_challenges", "kind IN ('MFA','OTP_LOGIN')")

    op.create_table(
        "user_mfa",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("secret_enc", sa.String(length=255), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_step", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "mfa_recovery_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_mfa_recovery_codes_user_id", "mfa_recovery_codes", ["user_id"], unique=False)
