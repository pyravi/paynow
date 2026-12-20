"""Provider-neutral BBPS mock and money operations.

Revision ID: 7fd5a223b44a
Revises: d9412c7a6e31
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7fd5a223b44a"
down_revision: str | None = "d9412c7a6e31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "bbps_bill_fetches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("biller_code", sa.String(length=40), nullable=False),
        sa.Column("biller_name", sa.String(length=120), nullable=False),
        sa.Column("customer_reference_hash", sa.String(length=64), nullable=False),
        sa.Column("bill_reference", sa.String(length=100), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("summary", sa.String(length=255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name="ck_bbps_bill_fetches_amount_positive"),
        sa.ForeignKeyConstraint(
            ["merchant_id"], ["merchants.id"], name="fk_bbps_bill_fetches_merchant_id_merchants", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_bbps_bill_fetches"),
    )
    op.create_index("ix_bbps_bill_fetches_merchant_created", "bbps_bill_fetches", ["merchant_id", "created_at"])

    op.create_table(
        "biller_commission_rates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("biller_code", sa.String(length=40), nullable=False),
        sa.Column("rate_bps", sa.Integer(), server_default="0", nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("rate_bps >= 0 AND rate_bps <= 10000", name="ck_biller_commission_rates_rate_bps_valid"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_biller_commission_rates_updated_by_users"),
        sa.PrimaryKeyConstraint("id", name="pk_biller_commission_rates"),
        sa.UniqueConstraint("biller_code", name="uq_biller_commission_rates_biller_code"),
    )

    op.create_table(
        "bbps_payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("bill_fetch_id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("initiated_by", sa.Uuid(), nullable=False),
        sa.Column("biller_code", sa.String(length=40), nullable=False),
        sa.Column("biller_name", sa.String(length=120), nullable=False),
        sa.Column("bill_reference", sa.String(length=100), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("commission_bps", sa.Integer(), server_default="0", nullable=False),
        sa.Column("commission_paise", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="PENDING", nullable=False),
        sa.Column("provider_reference", sa.String(length=100), nullable=True),
        sa.Column("provider_status", sa.String(length=20), nullable=True),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("hold_id", sa.Uuid(), nullable=False),
        sa.Column("ledger_transaction_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('PENDING','SUCCEEDED','FAILED','UNKNOWN','REFUND_PENDING','REFUNDED')",
            name="ck_bbps_payments_status_valid",
        ),
        sa.CheckConstraint(
            "amount_paise > 0 AND commission_paise >= 0 AND commission_paise <= amount_paise",
            name="ck_bbps_payments_amounts_valid",
        ),
        sa.CheckConstraint(
            "commission_bps >= 0 AND commission_bps <= 10000", name="ck_bbps_payments_commission_bps_valid"
        ),
        sa.CheckConstraint(
            "status NOT IN ('SUCCEEDED','REFUND_PENDING','REFUNDED') OR ledger_transaction_id IS NOT NULL",
            name="ck_bbps_payments_ledger_transaction_required",
        ),
        sa.ForeignKeyConstraint(
            ["bill_fetch_id"],
            ["bbps_bill_fetches.id"],
            name="fk_bbps_payments_bill_fetch_id_bbps_bill_fetches",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["hold_id"], ["ledger_holds.id"], name="fk_bbps_payments_hold_id_ledger_holds"),
        sa.ForeignKeyConstraint(["initiated_by"], ["users.id"], name="fk_bbps_payments_initiated_by_users"),
        sa.ForeignKeyConstraint(
            ["ledger_transaction_id"],
            ["ledger_transactions.id"],
            name="fk_bbps_payments_ledger_transaction_id_ledger_transactions",
        ),
        sa.ForeignKeyConstraint(
            ["merchant_id"], ["merchants.id"], name="fk_bbps_payments_merchant_id_merchants", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_bbps_payments"),
        sa.UniqueConstraint("bill_fetch_id", name="uq_bbps_payments_bill_fetch_id"),
        sa.UniqueConstraint("hold_id", name="uq_bbps_payments_hold_id"),
        sa.UniqueConstraint("idempotency_key", name="uq_bbps_payments_idempotency_key"),
        sa.UniqueConstraint("ledger_transaction_id", name="uq_bbps_payments_ledger_transaction_id"),
        sa.UniqueConstraint("provider_reference", name="uq_bbps_payments_provider_reference"),
    )
    op.create_index("ix_bbps_payments_merchant_created", "bbps_payments", ["merchant_id", "created_at"])
    op.create_index("ix_bbps_payments_status_created", "bbps_payments", ["status", "created_at"])

    op.create_table(
        "bbps_webhook_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("event_id", sa.String(length=100), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["bbps_payments.id"],
            name="fk_bbps_webhook_events_payment_id_bbps_payments",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_bbps_webhook_events"),
        sa.UniqueConstraint("event_id", name="uq_bbps_webhook_events_event_id"),
    )

    op.create_table(
        "refund_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=12), server_default="PENDING", nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("ledger_transaction_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('PENDING','PROCESSING','UNKNOWN','APPROVED','REJECTED','FAILED')",
            name="ck_refund_requests_status_valid",
        ),
        sa.CheckConstraint(
            "status != 'APPROVED' OR ledger_transaction_id IS NOT NULL",
            name="ck_refund_requests_ledger_transaction_required",
        ),
        sa.ForeignKeyConstraint(
            ["ledger_transaction_id"],
            ["ledger_transactions.id"],
            name="fk_refund_requests_ledger_transaction_id_ledger_transactions",
        ),
        sa.ForeignKeyConstraint(
            ["merchant_id"], ["merchants.id"], name="fk_refund_requests_merchant_id_merchants", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["bbps_payments.id"],
            name="fk_refund_requests_payment_id_bbps_payments",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], name="fk_refund_requests_requested_by_users"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], name="fk_refund_requests_reviewed_by_users"),
        sa.PrimaryKeyConstraint("id", name="pk_refund_requests"),
        sa.UniqueConstraint("payment_id", name="uq_refund_requests_payment_id"),
        sa.UniqueConstraint("ledger_transaction_id", name="uq_refund_requests_ledger_transaction_id"),
    )
    op.create_index("ix_refund_requests_status_created", "refund_requests", ["status", "created_at"])

    op.create_table(
        "bbps_disputes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("opened_by", sa.Uuid(), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=10), server_default="OPEN", nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("resolution_note", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('OPEN','RESOLVED','REJECTED')", name="ck_bbps_disputes_status_valid"),
        sa.ForeignKeyConstraint(
            ["merchant_id"], ["merchants.id"], name="fk_bbps_disputes_merchant_id_merchants", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["opened_by"], ["users.id"], name="fk_bbps_disputes_opened_by_users"),
        sa.ForeignKeyConstraint(
            ["payment_id"], ["bbps_payments.id"], name="fk_bbps_disputes_payment_id_bbps_payments", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], name="fk_bbps_disputes_reviewed_by_users"),
        sa.PrimaryKeyConstraint("id", name="pk_bbps_disputes"),
        sa.UniqueConstraint("payment_id", name="uq_bbps_disputes_payment_id"),
    )
    op.create_index("ix_bbps_disputes_status_created", "bbps_disputes", ["status", "created_at"])

    op.create_table(
        "provider_settlements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="PENDING", nullable=False),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("bank_utr", sa.String(length=35), nullable=True),
        sa.Column("ledger_transaction_id", sa.Uuid(), nullable=True),
        sa.Column("review_reason", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("amount_paise > 0", name="ck_provider_settlements_amount_positive"),
        sa.CheckConstraint("status IN ('PENDING','SETTLED','REJECTED')", name="ck_provider_settlements_status_valid"),
        sa.CheckConstraint(
            "status != 'SETTLED' OR (bank_utr IS NOT NULL AND ledger_transaction_id IS NOT NULL "
            "AND reviewed_by IS NOT NULL)",
            name="ck_provider_settlements_settled_evidence_required",
        ),
        sa.ForeignKeyConstraint(
            ["ledger_transaction_id"],
            ["ledger_transactions.id"],
            name="fk_provider_settlements_ledger_transaction_id_ledger_tr_32d7",
        ),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], name="fk_provider_settlements_requested_by_users"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], name="fk_provider_settlements_reviewed_by_users"),
        sa.PrimaryKeyConstraint("id", name="pk_provider_settlements"),
        sa.UniqueConstraint("bank_utr", name="uq_provider_settlements_bank_utr"),
        sa.UniqueConstraint("idempotency_key", name="uq_provider_settlements_idempotency_key"),
        sa.UniqueConstraint("ledger_transaction_id", name="uq_provider_settlements_ledger_transaction_id"),
    )
    op.create_index("ix_provider_settlements_status_created", "provider_settlements", ["status", "created_at"])

    op.create_table(
        "reconciliation_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("line_count", sa.Integer(), nullable=False),
        sa.Column("exception_count", sa.Integer(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "line_count >= 0 AND exception_count >= 0", name="ck_reconciliation_runs_counts_non_negative"
        ),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], name="fk_reconciliation_runs_uploaded_by_users"),
        sa.PrimaryKeyConstraint("id", name="pk_reconciliation_runs"),
    )
    op.create_index("ix_reconciliation_runs_created", "reconciliation_runs", ["created_at"])

    op.create_table(
        "reconciliation_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=True),
        sa.Column("provider_reference", sa.String(length=100), nullable=False),
        sa.Column("provider_status", sa.String(length=20), nullable=False),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("result", sa.String(length=20), nullable=False),
        sa.Column("detail", sa.String(length=255), nullable=False),
        sa.CheckConstraint(
            "result IN ('MATCHED','LOCAL_MISSING','STATUS_MISMATCH','AMOUNT_MISMATCH','UNKNOWN_REFERENCE')",
            name="ck_reconciliation_lines_result_valid",
        ),
        sa.CheckConstraint("amount_paise > 0", name="ck_reconciliation_lines_amount_positive"),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["bbps_payments.id"],
            name="fk_reconciliation_lines_payment_id_bbps_payments",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["reconciliation_runs.id"],
            name="fk_reconciliation_lines_run_id_reconciliation_runs",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_reconciliation_lines"),
    )
    op.create_index(
        "uq_reconciliation_lines_run_reference",
        "reconciliation_lines",
        ["run_id", "provider_reference"],
        unique=True,
    )

    op.execute(
        """
        INSERT INTO permissions (id, code, description)
        SELECT gen_random_uuid(), permission.code, permission.description
        FROM (VALUES
            ('bbps:read_own', 'Discover billers and read own BBPS payments'),
            ('bbps:pay_own', 'Fetch bills and initiate own BBPS payments'),
            ('bbps:read', 'View BBPS payments and billers'),
            ('commissions:read_own', 'View own earned commissions'),
            ('commissions:read', 'View commission rates and records'),
            ('commissions:manage', 'Configure biller commission rates'),
            ('refunds:request_own', 'Request a refund for own successful payment'),
            ('refunds:read', 'View refund requests'),
            ('refunds:review', 'Approve or reject refund requests'),
            ('disputes:open_own', 'Open a dispute for own BBPS payment'),
            ('disputes:read_own', 'View own disputes and refunds'),
            ('disputes:read', 'View merchant disputes'),
            ('disputes:review', 'Resolve or reject merchant disputes'),
            ('reconciliation:read', 'View provider reconciliation runs and exceptions'),
            ('reconciliation:import', 'Import provider reconciliation statements'),
            ('settlements:read', 'View provider settlements'),
            ('settlements:request', 'Request a provider settlement'),
            ('settlements:review', 'Confirm or reject provider settlements')
        ) AS permission(code, description)
        ON CONFLICT (code) DO NOTHING
        """
    )

    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT role.id, permission.id
        FROM (VALUES
            ('SUPER_ADMIN', 'bbps:read'),
            ('SUPER_ADMIN', 'commissions:read'),
            ('SUPER_ADMIN', 'commissions:manage'),
            ('SUPER_ADMIN', 'refunds:read'),
            ('SUPER_ADMIN', 'refunds:review'),
            ('SUPER_ADMIN', 'disputes:read'),
            ('SUPER_ADMIN', 'disputes:review'),
            ('SUPER_ADMIN', 'reconciliation:read'),
            ('SUPER_ADMIN', 'reconciliation:import'),
            ('SUPER_ADMIN', 'settlements:read'),
            ('SUPER_ADMIN', 'settlements:request'),
            ('SUPER_ADMIN', 'settlements:review'),
            ('OPS_MAKER', 'bbps:read'),
            ('OPS_MAKER', 'commissions:read'),
            ('OPS_MAKER', 'refunds:read'),
            ('OPS_MAKER', 'disputes:read'),
            ('OPS_MAKER', 'reconciliation:read'),
            ('OPS_MAKER', 'reconciliation:import'),
            ('OPS_MAKER', 'settlements:read'),
            ('OPS_MAKER', 'settlements:request'),
            ('OPS_CHECKER', 'bbps:read'),
            ('OPS_CHECKER', 'commissions:read'),
            ('OPS_CHECKER', 'refunds:read'),
            ('OPS_CHECKER', 'refunds:review'),
            ('OPS_CHECKER', 'disputes:read'),
            ('OPS_CHECKER', 'disputes:review'),
            ('OPS_CHECKER', 'reconciliation:read'),
            ('OPS_CHECKER', 'settlements:read'),
            ('OPS_CHECKER', 'settlements:review'),
            ('MERCHANT_OWNER', 'bbps:read_own'),
            ('MERCHANT_OWNER', 'bbps:pay_own'),
            ('MERCHANT_OWNER', 'commissions:read_own'),
            ('MERCHANT_OWNER', 'refunds:request_own'),
            ('MERCHANT_OWNER', 'disputes:open_own'),
            ('MERCHANT_OWNER', 'disputes:read_own'),
            ('MERCHANT_STAFF', 'bbps:read_own'),
            ('MERCHANT_STAFF', 'commissions:read_own'),
            ('MERCHANT_STAFF', 'disputes:read_own')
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
                'bbps:read_own', 'bbps:pay_own', 'bbps:read',
                'commissions:read_own', 'commissions:read', 'commissions:manage',
                'refunds:request_own', 'refunds:read', 'refunds:review',
                'disputes:open_own', 'disputes:read_own', 'disputes:read', 'disputes:review',
                'reconciliation:read', 'reconciliation:import',
                'settlements:read', 'settlements:request', 'settlements:review'
            )
        )
        """
    )
    op.execute(
        """
        DELETE FROM permissions WHERE code IN (
            'bbps:read_own', 'bbps:pay_own', 'bbps:read',
            'commissions:read_own', 'commissions:read', 'commissions:manage',
            'refunds:request_own', 'refunds:read', 'refunds:review',
            'disputes:open_own', 'disputes:read_own', 'disputes:read', 'disputes:review',
            'reconciliation:read', 'reconciliation:import',
            'settlements:read', 'settlements:request', 'settlements:review'
        )
        """
    )
    op.drop_index("uq_reconciliation_lines_run_reference", table_name="reconciliation_lines")
    op.drop_table("reconciliation_lines")
    op.drop_index("ix_reconciliation_runs_created", table_name="reconciliation_runs")
    op.drop_table("reconciliation_runs")
    op.drop_index("ix_provider_settlements_status_created", table_name="provider_settlements")
    op.drop_table("provider_settlements")
    op.drop_index("ix_bbps_disputes_status_created", table_name="bbps_disputes")
    op.drop_table("bbps_disputes")
    op.drop_index("ix_refund_requests_status_created", table_name="refund_requests")
    op.drop_table("refund_requests")
    op.drop_table("bbps_webhook_events")
    op.drop_index("ix_bbps_payments_status_created", table_name="bbps_payments")
    op.drop_index("ix_bbps_payments_merchant_created", table_name="bbps_payments")
    op.drop_table("bbps_payments")
    op.drop_table("biller_commission_rates")
    op.drop_index("ix_bbps_bill_fetches_merchant_created", table_name="bbps_bill_fetches")
    op.drop_table("bbps_bill_fetches")
