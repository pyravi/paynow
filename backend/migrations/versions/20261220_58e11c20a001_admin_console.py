"""Admin biller, provider, access-control and reports features.

Revision ID: 58e11c20a001
Revises: 7fd5a223b44a
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "58e11c20a001"
down_revision: str | None = "7fd5a223b44a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "biller_availability",
        sa.Column("biller_code", sa.String(length=40), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_biller_availability_updated_by_users"),
        sa.PrimaryKeyConstraint("biller_code", name="pk_biller_availability"),
    )
    op.create_table(
        "provider_runtime_config",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("provider_mode", sa.String(length=10), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_provider_runtime_config_singleton_id"),
        sa.CheckConstraint(
            "provider_mode IN ('mock','disabled')", name="ck_provider_runtime_config_provider_mode_valid"
        ),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_provider_runtime_config_updated_by_users"),
        sa.PrimaryKeyConstraint("id", name="pk_provider_runtime_config"),
    )

    op.execute(
        """
        INSERT INTO permissions (id, code, description)
        SELECT gen_random_uuid(), permission.code, permission.description
        FROM (VALUES
            ('bbps:biller_manage', 'Enable or disable supported BBPS billers'),
            ('providers:read', 'View BBPS provider mode configuration'),
            ('providers:manage', 'Configure mock or disabled BBPS provider mode'),
            ('access:manage', 'Manage admin role permissions and user role assignments'),
            ('reports:read', 'View BBPS operational summary reports')
        ) AS permission(code, description)
        ON CONFLICT (code) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT role.id, permission.id
        FROM (VALUES
            ('SUPER_ADMIN', 'bbps:biller_manage'),
            ('SUPER_ADMIN', 'providers:read'),
            ('SUPER_ADMIN', 'providers:manage'),
            ('SUPER_ADMIN', 'access:manage'),
            ('SUPER_ADMIN', 'reports:read'),
            ('OPS_MAKER', 'reports:read'),
            ('OPS_CHECKER', 'reports:read')
        ) AS grant_row(role_code, permission_code)
        JOIN roles AS role ON role.code = grant_row.role_code
        JOIN permissions AS permission ON permission.code = grant_row.permission_code
        ON CONFLICT DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DELETE FROM role_permissions
        WHERE permission_id IN (
            SELECT id FROM permissions WHERE code IN (
                'bbps:biller_manage', 'providers:read', 'providers:manage',
                'access:manage', 'reports:read'
            )
        )
        """
    )
    op.execute(
        """
        DELETE FROM permissions WHERE code IN (
            'bbps:biller_manage', 'providers:read', 'providers:manage',
            'access:manage', 'reports:read'
        )
        """
    )
    op.drop_table("provider_runtime_config")
    op.drop_table("biller_availability")
