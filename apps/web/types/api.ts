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
