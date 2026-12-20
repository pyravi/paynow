"use client";

import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, qs } from "@/lib/api";
import { formatDate, formatPaise } from "@/lib/utils";
import { Card, CardContent } from "@/components/ui/card";
import { Pagination } from "@/components/pagination";
import { Table, Td, Th } from "@/components/ui/table";
import type { StatementPage } from "@/types/api";

const PAGE_SIZE = 20;
const label = (kind: string) => kind.replaceAll("_", " ").toLowerCase().replace(/^./, (c) => c.toUpperCase());

export default function LedgerStatementPage() {
  const [page, setPage] = useState(1);
  const { data, error } = useQuery({
    queryKey: ["my-statement", page],
    queryFn: () => api<StatementPage>(`/merchant/ledger/statement${qs({ page, page_size: PAGE_SIZE })}`),
    placeholderData: keepPreviousData,
  });
  const b = data?.balance;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Ledger statement</h1>
        <p className="text-sm text-muted-foreground">Every credit and debit on your wallet, newest first.</p>
      </div>
      {error && <p className="text-sm text-destructive">{error.message}</p>}

      <div className="grid gap-4 sm:grid-cols-3">
        <Card>
          <CardContent>
            <div className="text-sm text-muted-foreground">Available balance</div>
            <div className="mt-1 text-3xl font-semibold text-primary">{b ? formatPaise(b.available_paise) : "-"}</div>
            <div className="mt-1 text-xs text-muted-foreground">What you can use right now</div>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <div className="text-sm text-muted-foreground">Reserved</div>
            <div className="mt-1 text-3xl font-semibold">{b ? formatPaise(b.reserved_paise) : "-"}</div>
            <div className="mt-1 text-xs text-muted-foreground">Held for payments in progress</div>
          </CardContent>
        </Card>
        <Card>
          <CardContent>
            <div className="text-sm text-muted-foreground">Total posted</div>
            <div className="mt-1 text-3xl font-semibold">{b ? formatPaise(b.posted_paise) : "-"}</div>
            <div className="mt-1 text-xs text-muted-foreground">Available plus reserved</div>
          </CardContent>
        </Card>
      </div>

      <Card>
        <Table>
          <thead>
            <tr>
              <Th>Date</Th>
              <Th>Details</Th>
              <Th className="text-right">Credit</Th>
              <Th className="text-right">Debit</Th>
              <Th className="text-right">Balance</Th>
            </tr>
          </thead>
          <tbody>
            {data?.items.map((r) => (
              <tr key={r.entry_id}>
                <Td className="whitespace-nowrap">{formatDate(r.posted_at)}</Td>
                <Td>
                  <div className="font-medium">{label(r.kind)}</div>
                  <div className="text-xs text-muted-foreground">
                    {r.description || "-"}
                    {r.reference_id ? ` · ${r.reference_id}` : ""}
                  </div>
                </Td>
                <Td className="text-right font-medium text-success">{r.direction === "CREDIT" ? formatPaise(r.amount_paise) : ""}</Td>
                <Td className="text-right font-medium text-destructive">{r.direction === "DEBIT" ? formatPaise(r.amount_paise) : ""}</Td>
                <Td className="text-right">{formatPaise(r.balance_after_paise)}</Td>
              </tr>
            ))}
            {data && data.items.length === 0 && (
              <tr>
                <Td colSpan={5} className="py-10 text-center text-muted-foreground">
                  No transactions yet. Funding will appear here once it is approved.
                </Td>
              </tr>
            )}
          </tbody>
        </Table>
        {data && <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onPage={setPage} />}
      </Card>
    </div>
  );
}
