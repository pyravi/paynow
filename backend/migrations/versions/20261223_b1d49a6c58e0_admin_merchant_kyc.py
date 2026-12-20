"""Allow operations admins to submit merchant KYC.

Revision ID: b1d49a6c58e0
Revises: 6e9a80cb41d2
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "b1d49a6c58e0"
down_revision: str | None = "6e9a80cb41d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO permissions (id, code, description)
        VALUES (
            gen_random_uuid(),
            'kyc:submit_for_merchant',
            'Enter and submit KYC documents on behalf of a merchant'
        )
        ON CONFLICT (code) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT role.id, permission.id
        FROM roles AS role
        JOIN permissions AS permission ON permission.code = 'kyc:submit_for_merchant'
        WHERE role.code IN ('SUPER_ADMIN', 'OPS_MAKER')
        ON CONFLICT DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM role_permissions
        WHERE permission_id IN (
            SELECT id FROM permissions WHERE code = 'kyc:submit_for_merchant'
        )
        """
    )
    op.execute("DELETE FROM permissions WHERE code = 'kyc:submit_for_merchant'")
