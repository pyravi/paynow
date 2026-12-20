"use client";

import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { CheckCircle2, TriangleAlert } from "lucide-react";
import { api, qs } from "@/lib/api";
import { can, useMe } from "@/hooks/use-auth";
import { cn, formatDate, formatPaise } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form";
import { Pagination } from "@/components/pagination";
import { Table, Td, Th } from "@/components/ui/table";
import type { Integrity, LedgerAccount, LedgerTransaction, Page } from "@/types/api";

const PAGE_SIZE = 15;
const label = (kind: string) => kind.replaceAll("_", " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());

function IntegrityBanner() {
  const { data } = useQuery({ queryKey: ["ledger-integrity"], queryFn: () => api<Integrity>("/admin/ledger/integrity") });
  if (!data) return null;
  const ok = data.balanced && data.projection_mismatches === 0;
  return (
    <div
      role="status"
      className={cn(
        "flex items-start gap-3 rounded-lg border px-4 py-3 text-sm",
        ok ? "border-success/40 bg-success/10" : "border-destructive/40 bg-destructive/10",
      )}
    >
      {ok ? <CheckCircle2 className="mt-0.5 h-5 w-5 text-success" aria-hidden /> : <TriangleAlert className="mt-0.5 h-5 w-5 text-destructive" aria-hidden />}
      <div>
        <div className="font-semibold">{ok ? "Ledger is consistent" : "Ledger needs attention"}</div>
        <div className="text-muted-foreground">
          {data.transactions} transactions, {data.entries} entries · debits {formatPaise(data.total_debits_paise)} = credits{" "}
          {formatPaise(data.total_credits_paise)} · {data.projection_mismatches} balance mismatches across {data.accounts_checked} accounts
        </div>
      </div>
    </div>
  );
}

function Accounts({ onOpen }: { onOpen: (a: LedgerAccount) => void }) {
  const [q, setQ] = useState("");
  const [owner, setOwner] = useState("");
  const [page, setPage] = useState(1);
  const { data } = useQuery({
    queryKey: ["ledger-accounts", q, owner, page],
    queryFn: () => api<Page<LedgerAccount>>(`/admin/ledger/accounts${qs({ q, owner_type: owner, page, page_size: PAGE_SIZE })}`),
    placeholderData: keepPreviousData,
  });
  return (
    <Card>
      <div className="flex flex-wrap gap-3 border-b p-4">
        <Input
          className="min-w-60 flex-1"
          placeholder="Search account code or merchant code"
          aria-label="Search accounts"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setPage(1);
          }}
        />
        <Select className="w-44" aria-label="Filter by owner" value={owner} onChange={(e) => { setOwner(e.target.value); setPage(1); }}>
          <option value="">All accounts</option>
          <option value="SYSTEM">System</option>
          <option value="MERCHANT">Merchant wallets</option>
        </Select>
      </div>
      <Table>
        <thead>
          <tr>
            <Th>Account</Th>
            <Th>Type</Th>
            <Th className="text-right">Posted</Th>
            <Th className="text-right">Reserved</Th>
            <Th className="text-right">Available</Th>
            <Th />
          </tr>
        </thead>
        <tbody>
          {data?.items.map((a) => (
            <tr key={a.id}>
              <Td>
                <div className="font-medium">{a.merchant_code ?? a.code.replace("SYS:", "")}</div>
                <div className="text-xs text-muted-foreground">{a.name}</div>
              </Td>
              <Td>{a.account_type.toLowerCase()}</Td>
              <Td className="text-right">{formatPaise(a.posted_paise)}</Td>
              <Td className="text-right">{formatPaise(a.reserved_paise)}</Td>
              <Td className="text-right font-medium">{formatPaise(a.available_paise)}</Td>
              <Td className="text-right">
                <Button variant="outline" size="sm" onClick={() => onOpen(a)}>
                  Transactions
                </Button>
              </Td>
            </tr>
          ))}
        </tbody>
      </Table>
      {data && <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onPage={setPage} />}
    </Card>
  );
}

function Transactions({ account, onClear }: { account: LedgerAccount | null; onClear: () => void }) {
  const [page, setPage] = useState(1);
  const { data } = useQuery({
    queryKey: ["ledger-txns", account?.id, page],
    queryFn: () => api<Page<LedgerTransaction>>(`/admin/ledger/transactions${qs({ account_id: account?.id, page, page_size: PAGE_SIZE })}`),
    placeholderData: keepPreviousData,
  });
  return (
    <Card>
      {account && (
        <div className="flex items-center justify-between border-b px-4 py-3 text-sm">
          <span>
            Showing transactions for <b>{account.merchant_code ?? account.code}</b>
          </span>
          <Button variant="outline" size="sm" onClick={onClear}>
            Show all
          </Button>
        </div>
      )}
      <Table>
        <thead>
          <tr>
            <Th>When</Th>
            <Th>Transaction</Th>
            <Th>Entries (debit / credit)</Th>
          </tr>
        </thead>
        <tbody>
          {data?.items.map((t) => (
            <tr key={t.id}>
              <Td className="whitespace-nowrap">{formatDate(t.posted_at)}</Td>
              <Td>
                <div className="font-medium">{label(t.kind)}</div>
                <div className="text-xs text-muted-foreground">
                  {t.description || "-"}
                  {t.reference_id ? ` · ${t.reference_id}` : ""}
                  {t.reverses_transaction_id ? " · reverses an earlier transaction" : ""}
                </div>
              </Td>
              <Td>
                <ul className="space-y-1">
                  {t.entries.map((e) => (
                    <li key={e.id} className="flex items-center justify-between gap-6">
                      <span>
                        <span className={cn("mr-2 inline-block w-12 text-xs font-semibold", e.direction === "DEBIT" ? "text-destructive" : "text-success")}>
                          {e.direction === "DEBIT" ? "Debit" : "Credit"}
                        </span>
                        {e.account_code.startsWith("MERCHANT:") ? "Merchant wallet" : e.account_code.replace("SYS:", "")}
                      </span>
                      <span className="font-mono text-xs">{formatPaise(e.amount_paise)}</span>
                    </li>
                  ))}
                </ul>
              </Td>
            </tr>
          ))}
          {data && data.items.length === 0 && (
            <tr>
              <Td colSpan={3} className="py-10 text-center text-muted-foreground">
                No transactions yet.
              </Td>
            </tr>
          )}
        </tbody>
      </Table>
      {data && <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onPage={setPage} />}
    </Card>
  );
}

export default function LedgerExplorerPage() {
  const { data: me } = useMe();
  const [tab, setTab] = useState<"accounts" | "transactions">("accounts");
  const [account, setAccount] = useState<LedgerAccount | null>(null);
  if (me && !can(me, "ledger:read")) return <p className="text-sm text-muted-foreground">Your role cannot view the ledger.</p>;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Ledger explorer</h1>
        <p className="text-sm text-muted-foreground">Read-only view of accounts and immutable postings. No balance can be edited here.</p>
      </div>
      <IntegrityBanner />
      <div role="tablist" className="inline-flex rounded-md bg-muted p-1 text-sm font-medium">
        {(["accounts", "transactions"] as const).map((t) => (
          <button
            key={t}
            role="tab"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
            className={cn("rounded px-4 py-1.5", tab === t ? "bg-card shadow-sm" : "text-muted-foreground")}
          >
            {t === "accounts" ? "Accounts" : "Transactions"}
          </button>
        ))}
      </div>
      {tab === "accounts" ? (
        <Accounts
          onOpen={(a) => {
            setAccount(a);
            setTab("transactions");
          }}
        />
      ) : (
        <Transactions account={account} onClear={() => setAccount(null)} />
      )}
    </div>
  );
}
