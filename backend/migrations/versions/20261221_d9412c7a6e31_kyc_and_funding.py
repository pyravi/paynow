"""KYC, evidence uploads, funding requests and bank reconciliation.

Revision ID: d9412c7a6e31
Revises: a16e9d53b27c
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d9412c7a6e31"
down_revision: str | None = "a16e9d53b27c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "kyc_cases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="DRAFT", nullable=False),
        sa.Column("pan_encrypted", sa.String(length=255), nullable=False),
        sa.Column("pan_last4", sa.String(length=4), nullable=False),
        sa.Column("gstin", sa.String(length=15), nullable=True),
        sa.Column("consent_version", sa.String(length=40), nullable=True),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consent_ip", sa.String(length=45), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_reason", sa.String(length=500), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('DRAFT','PENDING','APPROVED','REJECTED')", name="ck_kyc_cases_status_valid"),
        sa.CheckConstraint("version > 0", name="ck_kyc_cases_version_positive"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_kyc_cases_created_by_users"),
        sa.ForeignKeyConstraint(
            ["merchant_id"], ["merchants.id"], name="fk_kyc_cases_merchant_id_merchants", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], name="fk_kyc_cases_reviewed_by_users"),
        sa.PrimaryKeyConstraint("id", name="pk_kyc_cases"),
    )
    op.create_index("ix_kyc_cases_merchant_status", "kyc_cases", ["merchant_id", "status"])
    op.create_index("uq_kyc_cases_merchant_version", "kyc_cases", ["merchant_id", "version"], unique=True)

    op.create_table(
        "kyc_evidence",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("document_type", sa.String(length=20), nullable=False),
        sa.Column("storage_key", sa.String(length=255), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=40), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "document_type IN ('PAN_CARD','BUSINESS_PROOF','ADDRESS_PROOF')",
            name="ck_kyc_evidence_document_type_valid",
        ),
        sa.CheckConstraint("size_bytes > 0 AND size_bytes <= 10485760", name="ck_kyc_evidence_size_valid"),
        sa.ForeignKeyConstraint(
            ["case_id"], ["kyc_cases.id"], name="fk_kyc_evidence_case_id_kyc_cases", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], name="fk_kyc_evidence_uploaded_by_users"),
        sa.PrimaryKeyConstraint("id", name="pk_kyc_evidence"),
        sa.UniqueConstraint("storage_key", name="uq_kyc_evidence_storage_key"),
    )
    op.create_index("ix_kyc_evidence_case", "kyc_evidence", ["case_id"])

    op.create_table(
        "bank_statement_imports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("line_count", sa.Integer(), nullable=False),
        sa.Column("uploaded_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"], name="fk_bank_statement_imports_uploaded_by_users"),
        sa.PrimaryKeyConstraint("id", name="pk_bank_statement_imports"),
    )

    op.create_table(
        "funding_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("utr", sa.String(length=35), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="PENDING", nullable=False),
        sa.Column("matched_by", sa.Uuid(), nullable=True),
        sa.Column("matched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_reason", sa.String(length=500), nullable=True),
        sa.Column("ledger_transaction_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('PENDING','MATCHED','APPROVED','REJECTED')",
            name="ck_funding_requests_status_valid",
        ),
        sa.CheckConstraint(
            "amount_paise > 0 AND amount_paise <= 10000000000000", name="ck_funding_requests_amount_valid"
        ),
        sa.ForeignKeyConstraint(
            ["ledger_transaction_id"],
            ["ledger_transactions.id"],
            name="fk_funding_requests_ledger_transaction_id_ledger_transactions",
        ),
        sa.ForeignKeyConstraint(["matched_by"], ["users.id"], name="fk_funding_requests_matched_by_users"),
        sa.ForeignKeyConstraint(
            ["merchant_id"], ["merchants.id"], name="fk_funding_requests_merchant_id_merchants", ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], name="fk_funding_requests_requested_by_users"),
        sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], name="fk_funding_requests_reviewed_by_users"),
        sa.PrimaryKeyConstraint("id", name="pk_funding_requests"),
        sa.UniqueConstraint("ledger_transaction_id", name="uq_funding_requests_ledger_transaction_id"),
        sa.UniqueConstraint("utr", name="uq_funding_requests_utr"),
    )
    op.create_index("ix_funding_requests_merchant_created", "funding_requests", ["merchant_id", "created_at"])
    op.create_index("ix_funding_requests_status", "funding_requests", ["status"])

    op.create_table(
        "bank_statement_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("import_id", sa.Uuid(), nullable=False),
        sa.Column("line_number", sa.Integer(), nullable=False),
        sa.Column("transaction_date", sa.Date(), nullable=False),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("utr", sa.String(length=35), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="UNMATCHED", nullable=False),
        sa.Column("funding_request_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount_paise > 0", name="ck_bank_statement_lines_amount_positive"),
        sa.CheckConstraint(
            "status IN ('UNMATCHED','MATCHED','CREDITED','REJECTED')",
            name="ck_bank_statement_lines_status_valid",
        ),
        sa.ForeignKeyConstraint(
            ["funding_request_id"],
            ["funding_requests.id"],
            name="fk_bank_statement_lines_funding_request_id_funding_requests",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["import_id"],
            ["bank_statement_imports.id"],
            name="fk_bank_statement_lines_import_id_bank_statement_imports",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_bank_statement_lines"),
        sa.UniqueConstraint("funding_request_id", name="uq_bank_statement_lines_funding_request_id"),
        sa.UniqueConstraint("utr", name="uq_bank_statement_lines_utr"),
    )
    op.create_index("ix_bank_statement_lines_status_date", "bank_statement_lines", ["status", "transaction_date"])
    op.create_index(
        "uq_bank_statement_lines_import_line", "bank_statement_lines", ["import_id", "line_number"], unique=True
    )

    op.execute(
        """
        INSERT INTO permissions (id, code, description)
        SELECT gen_random_uuid(), permission.code, permission.description
        FROM (VALUES
            ('kyc:read_own', 'View own KYC status'),
            ('kyc:submit_own', 'Submit own KYC documents'),
            ('kyc:review', 'Review merchant KYC submissions'),
            ('funding:request_own', 'Request funding for own merchant account'),
            ('funding:read_own', 'View own funding requests'),
            ('funding:read', 'View funding requests and bank statement lines'),
            ('funding:import', 'Import bank statements'),
            ('funding:match', 'Match funding requests to bank statement lines'),
            ('funding:review', 'Approve or reject matched funding requests')
        ) AS permission(code, description)
        ON CONFLICT (code) DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT role.id, permission.id
        FROM (VALUES
            ('SUPER_ADMIN', 'kyc:review'),
            ('SUPER_ADMIN', 'funding:read'),
            ('SUPER_ADMIN', 'funding:import'),
            ('SUPER_ADMIN', 'funding:match'),
            ('SUPER_ADMIN', 'funding:review'),
            ('OPS_MAKER', 'kyc:review'),
            ('OPS_MAKER', 'funding:read'),
            ('OPS_MAKER', 'funding:import'),
            ('OPS_MAKER', 'funding:match'),
            ('OPS_CHECKER', 'kyc:review'),
            ('OPS_CHECKER', 'funding:read'),
            ('OPS_CHECKER', 'funding:review'),
            ('MERCHANT_OWNER', 'kyc:read_own'),
            ('MERCHANT_OWNER', 'kyc:submit_own'),
            ('MERCHANT_OWNER', 'funding:read_own'),
            ('MERCHANT_OWNER', 'funding:request_own'),
            ('MERCHANT_STAFF', 'kyc:read_own'),
            ('MERCHANT_STAFF', 'funding:read_own')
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
                'kyc:read_own', 'kyc:submit_own', 'kyc:review',
                'funding:request_own', 'funding:read_own', 'funding:read',
                'funding:import', 'funding:match', 'funding:review'
            )
        )
        """
    )
    op.execute(
        """
        DELETE FROM permissions WHERE code IN (
            'kyc:read_own', 'kyc:submit_own', 'kyc:review',
            'funding:request_own', 'funding:read_own', 'funding:read',
            'funding:import', 'funding:match', 'funding:review'
        )
        """
    )
    op.drop_index("uq_bank_statement_lines_import_line", table_name="bank_statement_lines")
    op.drop_index("ix_bank_statement_lines_status_date", table_name="bank_statement_lines")
    op.drop_table("bank_statement_lines")
    op.drop_index("ix_funding_requests_status", table_name="funding_requests")
    op.drop_index("ix_funding_requests_merchant_created", table_name="funding_requests")
    op.drop_table("funding_requests")
    op.drop_table("bank_statement_imports")
    op.drop_index("ix_kyc_evidence_case", table_name="kyc_evidence")
    op.drop_table("kyc_evidence")
    op.drop_index("uq_kyc_cases_merchant_version", table_name="kyc_cases")
    op.drop_index("ix_kyc_cases_merchant_status", table_name="kyc_cases")
    op.drop_table("kyc_cases")
