export type MerchantStatus = "PENDING" | "ACTIVE" | "SUSPENDED" | "CLOSED";

export interface Me {
  id: string;
  email: string;
  full_name: string;
  user_type: "ADMIN" | "MERCHANT";
  roles: string[];
  permissions: string[];
  merchant_id: string | null;
}

export interface Profile {
  contact_person: string | null;
  address_line1: string | null;
  city: string | null;
  state: string | null;
  pincode: string | null;
}

export interface Merchant {
  id: string;
  code: string;
  legal_name: string;
  trade_name: string | null;
  email: string;
  mobile: string;
  status: MerchantStatus;
  status_reason: string | null;
  created_at: string;
  updated_at: string;
  profile: Profile | null;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface MerchantStats {
  total: number;
  by_status: Partial<Record<MerchantStatus, number>>;
}

export interface AuditLog {
  id: string;
  occurred_at: string;
  actor_type: string;
  actor_user_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  merchant_id: string | null;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  meta: Record<string, unknown> | null;
}

export interface LoginResult {
  status: "ok";
  user: Me;
}

export interface PublicConfig {
  otp_login_enabled: boolean;
  otp_dev_echo: boolean;
  captcha: { provider: "none" | "mock" | "turnstile" | "hcaptcha" | "recaptcha"; site_key: string };
}

export interface OtpIssued {
  challenge_id: string;
  expires_in: number;
  resend_after: number;
  dev_otp: string | null;
}

export interface Balance {
  posted_paise: number;
  reserved_paise: number;
  available_paise: number;
}

export interface StatementRow {
  entry_id: number;
  transaction_id: string;
  posted_at: string;
  kind: string;
  description: string;
  reference_type: string | null;
  reference_id: string | null;
  direction: "DEBIT" | "CREDIT";
  amount_paise: number;
  balance_after_paise: number;
}

export interface StatementPage extends Page<StatementRow> {
  balance: Balance;
}

export interface LedgerAccount extends Balance {
  id: string;
  code: string;
  name: string;
  account_type: string;
  owner_type: "SYSTEM" | "MERCHANT";
  merchant_id: string | null;
  merchant_code: string | null;
  allow_negative: boolean;
}

export interface LedgerEntry {
  id: number;
  account_id: string;
  account_code: string;
  account_name: string;
  direction: "DEBIT" | "CREDIT";
  amount_paise: number;
  balance_after_paise: number;
}

export interface LedgerTransaction {
  id: string;
  kind: string;
  description: string;
  reference_type: string | null;
  reference_id: string | null;
  posted_at: string;
  reverses_transaction_id: string | null;
  entries: LedgerEntry[];
}

export interface Integrity {
  transactions: number;
  entries: number;
  total_debits_paise: number;
  total_credits_paise: number;
  balanced: boolean;
  accounts_checked: number;
  projection_mismatches: number;
}

export type KycStatus = "DRAFT" | "PENDING" | "APPROVED" | "REJECTED";
export type FundingStatus = "PENDING" | "MATCHED" | "APPROVED" | "REJECTED";

export interface KycEvidence {
  id: string;
  document_type: "PAN_CARD" | "BUSINESS_PROOF" | "ADDRESS_PROOF";
  filename: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  created_at: string;
}

export interface KycCase {
  id: string;
  merchant_id: string;
  merchant_code: string;
  merchant_name: string;
  version: number;
  status: KycStatus;
  pan_last4: string;
  gstin: string | null;
  consent_version: string | null;
  consented_at: string | null;
  submitted_at: string | null;
  reviewed_at: string | null;
  review_reason: string | null;
  evidence: KycEvidence[];
}

export interface FundingRequest {
  id: string;
  merchant_id: string;
  merchant_code: string;
  merchant_name: string;
  amount_paise: number;
  utr: string;
  status: FundingStatus;
  matched_at: string | null;
  reviewed_at: string | null;
  review_reason: string | null;
  ledger_transaction_id: string | null;
  evidence_filename: string | null;
  evidence_content_type: string | null;
  evidence_size_bytes: number | null;
  evidence_uploaded_at: string | null;
  created_at: string;
}

export type PayoutStatus = "PENDING" | "APPROVED" | "PAID" | "REJECTED";

export interface PayoutRequest {
  id: string;
  merchant_id: string;
  merchant_code: string;
  merchant_name: string;
  amount_paise: number;
  beneficiary_name: string;
  account_last4: string;
  ifsc: string;
  status: PayoutStatus;
  bank_utr: string | null;
  approved_at: string | null;
  paid_at: string | null;
  reviewed_at: string | null;
  review_reason: string | null;
  created_at: string;
}

export interface PayoutBeneficiary {
  beneficiary_name: string;
  account_number: string;
  ifsc: string;
}

export interface StatementLine {
  id: string;
  import_id: string;
  line_number: number;
  transaction_date: string;
  amount_paise: number;
  utr: string;
  description: string;
  status: "UNMATCHED" | "MATCHED" | "CREDITED" | "REJECTED";
}

export interface Biller {
  code: string;
  name: string;
  category: string;
  customer_reference_label: string;
}

export interface ManagedBiller extends Biller {
  enabled: boolean;
}

export interface ProviderConfig {
  mode: "mock" | "disabled";
  source: "environment" | "database";
  updated_by: string | null;
  updated_at: string | null;
}

export interface Permission {
  code: string;
  description: string;
}

export interface AccessRole {
  id: string;
  code: string;
  name: string;
  user_type: "ADMIN" | "MERCHANT";
  permission_codes: string[];
  editable: boolean;
}

export interface AdminUser {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  role_codes: string[];
}

export interface WorkflowReport {
  total: number;
  by_status: Record<string, number>;
  amount_paise: number;
}

export interface OperationsReport {
  start_date: string;
  end_date: string;
  payments: {
    total: number;
    by_status: Record<string, number>;
    gross_amount_paise: number;
    succeeded_amount_paise: number;
    net_commission_paise: number;
  };
  refunds: WorkflowReport;
  disputes: WorkflowReport;
  settlements: WorkflowReport;
  reconciliation: {
    total_runs: number;
    total_lines: number;
    total_exceptions: number;
  };
}

export interface BillFetch {
  id: string;
  biller_code: string;
  biller_name: string;
  bill_reference: string;
  amount_paise: number;
  summary: string;
  expires_at: string;
}

export interface BbpsPayment {
  id: string;
  biller_code: string;
  biller_name: string;
  bill_reference: string;
  amount_paise: number;
  commission_bps: number;
  commission_paise: number;
  status: "PENDING" | "SUCCEEDED" | "FAILED" | "UNKNOWN" | "REFUND_PENDING" | "REFUNDED";
  provider_reference: string | null;
  ledger_transaction_id: string | null;
  created_at: string;
}

export interface CommissionRate {
  biller_code: string;
  biller_name: string;
  rate_bps: number;
  updated_by: string | null;
  updated_at: string | null;
}

export interface CommissionRecord {
  payment_id: string;
  biller_code: string;
  biller_name: string;
  amount_paise: number;
  commission_bps: number;
  commission_paise: number;
  created_at: string;
}

export interface RefundRequest {
  id: string;
  payment_id: string;
  merchant_id: string;
  status: "PENDING" | "PROCESSING" | "UNKNOWN" | "APPROVED" | "REJECTED" | "FAILED";
  reason: string;
  ledger_transaction_id: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface Dispute {
  id: string;
  payment_id: string;
  merchant_id: string;
  status: "OPEN" | "RESOLVED" | "REJECTED";
  reason: string;
  resolution_note: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface ProviderSettlement {
  id: string;
  amount_paise: number;
  status: "PENDING" | "SETTLED" | "REJECTED";
  bank_utr: string | null;
  ledger_transaction_id: string | null;
  requested_by: string;
  reviewed_by: string | null;
  review_reason: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface ReconciliationRun {
  id: string;
  filename: string;
  sha256: string;
  line_count: number;
  exception_count: number;
  created_at: string;
}

export interface ReconciliationLine {
  id: string;
  run_id: string;
  payment_id: string | null;
  provider_reference: string;
  provider_status: string;
  transaction_date: string;
  amount_paise: number;
  result: "MATCHED" | "LOCAL_MISSING" | "STATUS_MISMATCH" | "AMOUNT_MISMATCH" | "UNKNOWN_REFERENCE";
  detail: string;
}
