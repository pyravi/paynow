"""Ensure Super Admin can manage access control.

Revision ID: a7c4f1d8e903
Revises: 58e11c20a001
Create Date: 2026-12-20
"""

from collections.abc import Sequence

from alembic import op

revision: str = "a7c4f1d8e903"
down_revision: str | None = "58e11c20a001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        INSERT INTO roles (id, code, name, user_type)
        VALUES (gen_random_uuid(), 'SUPER_ADMIN', 'Super Admin', 'ADMIN')
        ON CONFLICT (code) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO permissions (id, code, description)
        VALUES (gen_random_uuid(), 'access:manage', 'Manage admin role permissions and user role assignments')
        ON CONFLICT (code) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT role.id, permission.id
        FROM roles AS role
        JOIN permissions AS permission ON permission.code = 'access:manage'
        WHERE role.code = 'SUPER_ADMIN'
        ON CONFLICT DO NOTHING
        """
    )


def downgrade() -> None:
    # Shared RBAC reference data may predate this backfill and must not be removed here.
    pass
