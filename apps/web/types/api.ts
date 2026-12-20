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
