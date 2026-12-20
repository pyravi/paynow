export interface NavItem {
  label: string;
  href?: string; // no href = planned for a later sprint
}

export const merchantNav: NavItem[] = [
  { label: "Dashboard", href: "/merchant" },
  { label: "KYC and Profile", href: "/merchant/profile" },
  { label: "Fund Wallet" },
  { label: "Funding History" },
  { label: "BBPS Categories" },
  { label: "Biller Search" },
  { label: "Bill Fetch" },
  { label: "Bill Payment" },
  { label: "Transaction History" },
  { label: "Ledger Statement", href: "/merchant/ledger" },
  { label: "Commission Details" },
  { label: "Refunds and Disputes" },
  { label: "Reports" },
  { label: "User Management" },
];

export const adminNav: NavItem[] = [
  { label: "Dashboard", href: "/admin" },
  { label: "Merchant Management", href: "/admin/merchants" },
  { label: "Audit Logs", href: "/admin/audit-logs" },
  { label: "Merchant KYC" },
  { label: "Funding Requests" },
  { label: "Funding Approvals" },
  { label: "Bank Transaction Matching" },
  { label: "Ledger Explorer", href: "/admin/ledger" },
  { label: "BBPS Transactions" },
  { label: "Biller Management" },
  { label: "Commission Configuration" },
  { label: "Reconciliation" },
  { label: "Refunds and Disputes" },
  { label: "Roles and Permissions" },
  { label: "Provider Configuration" },
  { label: "Operational Reports" },
];
