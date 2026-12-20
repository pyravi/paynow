export interface NavItem {
  label: string;
  href?: string; // no href = planned for a later sprint
}

export const merchantNav: NavItem[] = [
  { label: "Dashboard", href: "/merchant" },
  { label: "KYC and Profile", href: "/merchant/profile" },
  { label: "KYC submission", href: "/merchant/kyc" },
  { label: "Funding and history", href: "/merchant/funding" },
  { label: "Payout requests", href: "/merchant/payouts" },
  { label: "BBPS Categories" },
  { label: "Biller Search" },
  { label: "Bill Fetch" },
  { label: "Bill Payment", href: "/merchant/bbps" },
  { label: "Transaction History", href: "/merchant/bbps" },
  { label: "Ledger Statement", href: "/merchant/ledger" },
  { label: "Commission Details", href: "/merchant/bbps" },
  { label: "Refunds and Disputes", href: "/merchant/bbps" },
  { label: "Reports" },
  { label: "User Management" },
];

export const adminNav: NavItem[] = [
  { label: "Dashboard", href: "/admin" },
  { label: "Merchant Management", href: "/admin/merchants" },
  { label: "Audit Logs", href: "/admin/audit-logs" },
  { label: "Merchant KYC", href: "/admin/kyc" },
  { label: "Funding and Reconciliation", href: "/admin/funding" },
  { label: "Merchant Payouts", href: "/admin/payouts" },
  { label: "Ledger Explorer", href: "/admin/ledger" },
  { label: "BBPS Transactions", href: "/admin/bbps" },
  { label: "Biller Management", href: "/admin/billers" },
  { label: "Commission Configuration", href: "/admin/bbps" },
  { label: "Reconciliation", href: "/admin/reconciliation" },
  { label: "Refunds and Disputes", href: "/admin/bbps" },
  { label: "Provider Settlements", href: "/admin/bbps" },
  { label: "Roles and Permissions", href: "/admin/access" },
  { label: "Provider Configuration", href: "/admin/providers" },
  { label: "Operational Reports", href: "/admin/reports" },
];
