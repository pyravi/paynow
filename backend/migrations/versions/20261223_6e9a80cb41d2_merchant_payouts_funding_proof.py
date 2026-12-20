"""Add merchant funding evidence and payout requests.

Revision ID: 6e9a80cb41d2
Revises: a7c4f1d8e903
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "6e9a80cb41d2"
down_revision: str | None = "a7c4f1d8e903"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("funding_requests", sa.Column("evidence_storage_key", sa.String(length=512), nullable=True))
    op.add_column("funding_requests", sa.Column("evidence_filename", sa.String(length=255), nullable=True))
    op.add_column("funding_requests", sa.Column("evidence_content_type", sa.String(length=100), nullable=True))
    op.add_column("funding_requests", sa.Column("evidence_size_bytes", sa.Integer(), nullable=True))
    op.add_column("funding_requests", sa.Column("evidence_sha256", sa.String(length=64), nullable=True))
    op.add_column("funding_requests", sa.Column("evidence_uploaded_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "merchant_payout_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("beneficiary_name", sa.String(length=200), nullable=False),
        sa.Column("account_number_encrypted", sa.String(length=512), nullable=False),
        sa.Column("account_last4", sa.String(length=4), nullable=False),
        sa.Column("ifsc", sa.String(length=11), nullable=False),
        sa.Column("hold_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="PENDING", nullable=False),
        sa.Column("bank_utr", sa.String(length=35), nullable=True),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_by", sa.Uuid(), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_reason", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('PENDING','APPROVED','PAID','REJECTED')",
            name="ck_merchant_payout_requests_status_valid",
        ),
        sa.CheckConstraint(
            "amount_paise > 0 AND amount_paise <= 10000000000000",
            name="ck_merchant_payout_requests_amount_valid",
        ),
        sa.ForeignKeyConstraint(
            ["merchant_id"],
            ["merchants.id"],
            name="fk_merchant_payout_requests_merchant_id_merchants",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], name="fk_merchant_payout_requests_requested_by_users"),
        sa.ForeignKeyConstraint(
            ["hold_id"], ["ledger_holds.id"], name="fk_merchant_payout_requests_hold_id_ledger_holds"
        ),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], name="fk_merchant_payout_requests_approved_by_users"),
        sa.ForeignKeyConstraint(["paid_by"], ["users.id"], name="fk_merchant_payout_requests_paid_by_users"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], name="fk_merchant_payout_requests_reviewed_by_users"),
        sa.PrimaryKeyConstraint("id", name="pk_merchant_payout_requests"),
        sa.UniqueConstraint("hold_id", name="uq_merchant_payout_requests_hold_id"),
        sa.UniqueConstraint("idempotency_key", name="uq_merchant_payout_requests_idempotency_key"),
        sa.UniqueConstraint("bank_utr", name="uq_merchant_payout_requests_bank_utr"),
    )
    op.create_index(
        "ix_merchant_payout_requests_merchant_created",
        "merchant_payout_requests",
        ["merchant_id", "created_at"],
    )
    op.create_index("ix_merchant_payout_requests_status", "merchant_payout_requests", ["status"])

    op.execute(
        """
        INSERT INTO permissions (id, code, description)
        SELECT gen_random_uuid(), permission.code, permission.description
        FROM (VALUES
            ('payouts:request_own', 'Request payouts from own merchant wallet'),
            ('payouts:read_own', 'View own merchant payout requests'),
            ('payouts:read', 'View merchant payout requests'),
            ('payouts:review', 'Approve or reject merchant payout requests'),
            ('payouts:confirm', 'Record completed merchant bank payouts'),
            ('payouts:beneficiary', 'View full bank details for approved payout processing')
        ) AS permission(code, description)
        ON CONFLICT (code) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT role.id, permission.id
        FROM (VALUES
            ('SUPER_ADMIN', 'payouts:read'),
            ('SUPER_ADMIN', 'payouts:review'),
            ('SUPER_ADMIN', 'payouts:confirm'),
            ('SUPER_ADMIN', 'payouts:beneficiary'),
            ('OPS_MAKER', 'payouts:read'),
            ('OPS_CHECKER', 'payouts:read'),
            ('OPS_CHECKER', 'payouts:review'),
            ('OPS_CHECKER', 'payouts:confirm'),
            ('OPS_CHECKER', 'payouts:beneficiary'),
            ('MERCHANT_OWNER', 'payouts:request_own'),
            ('MERCHANT_OWNER', 'payouts:read_own'),
            ('MERCHANT_STAFF', 'payouts:read_own')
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
            SELECT id FROM permissions WHERE code LIKE 'payouts:%'
        )
        """
    )
    op.execute("DELETE FROM permissions WHERE code LIKE 'payouts:%'")
    op.drop_index("ix_merchant_payout_requests_status", table_name="merchant_payout_requests")
    op.drop_index("ix_merchant_payout_requests_merchant_created", table_name="merchant_payout_requests")
    op.drop_table("merchant_payout_requests")
    op.drop_column("funding_requests", "evidence_uploaded_at")
    op.drop_column("funding_requests", "evidence_sha256")
    op.drop_column("funding_requests", "evidence_size_bytes")
    op.drop_column("funding_requests", "evidence_content_type")
    op.drop_column("funding_requests", "evidence_filename")
    op.drop_column("funding_requests", "evidence_storage_key")
