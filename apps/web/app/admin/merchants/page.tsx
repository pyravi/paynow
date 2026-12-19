"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { api, qs } from "@/lib/api";
import { can, useMe } from "@/hooks/use-auth";
import { buttonVariants } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Select } from "@/components/ui/form";
import { Pagination } from "@/components/pagination";
import { StatusBadge } from "@/components/ui/badge";
import { Table, Td, Th } from "@/components/ui/table";
import { cn, formatDate } from "@/lib/utils";
import type { Merchant, Page } from "@/types/api";

const PAGE_SIZE = 20;

export default function MerchantsPage() {
  const { data: me } = useMe();
  const [q, setQ] = useState("");
  const [debounced, setDebounced] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);

  useEffect(() => {
    const t = setTimeout(() => {
      setDebounced(q);
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [q]);

  const { data, isLoading, error } = useQuery({
    queryKey: ["merchants", { debounced, status, page }],
    queryFn: () => api<Page<Merchant>>(`/admin/merchants${qs({ q: debounced, status, page, page_size: PAGE_SIZE })}`),
    placeholderData: keepPreviousData,
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Merchants</h1>
          <p className="text-sm text-muted-foreground">Search, review and manage registered merchants.</p>
        </div>
        {can(me, "merchants:create") && (
          <Link href="/admin/merchants/new" className={cn(buttonVariants())}>
            <Plus className="h-4 w-4" aria-hidden /> Register merchant
          </Link>
        )}
      </div>

      <Card>
        <div className="flex flex-wrap gap-3 border-b p-4">
          <div className="relative min-w-60 flex-1">
            <Search className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-muted-foreground" aria-hidden />
            <Input
              className="pl-9"
              placeholder="Search name, code, email or mobile"
              aria-label="Search merchants"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>
          <Select
            className="w-44"
            aria-label="Filter by status"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All statuses</option>
            <option value="PENDING">Pending</option>
            <option value="ACTIVE">Active</option>
            <option value="SUSPENDED">Suspended</option>
            <option value="CLOSED">Closed</option>
          </Select>
        </div>

        {error && <p className="p-4 text-sm text-destructive">{error.message}</p>}
        <Table>
          <thead>
            <tr>
              <Th>Code</Th>
              <Th>Merchant</Th>
              <Th>Contact</Th>
              <Th>Status</Th>
              <Th>Registered</Th>
            </tr>
          </thead>
          <tbody>
            {data?.items.map((m) => (
              <tr key={m.id} className="hover:bg-muted/50">
                <Td>
                  <Link className="font-medium text-primary" href={`/admin/merchants/${m.id}`}>
                    {m.code}
                  </Link>
                </Td>
                <Td>
                  <div className="font-medium">{m.trade_name ?? m.legal_name}</div>
                  {m.trade_name && <div className="text-xs text-muted-foreground">{m.legal_name}</div>}
                </Td>
                <Td>
                  <div>{m.email}</div>
                  <div className="text-xs text-muted-foreground">{m.mobile}</div>
                </Td>
                <Td>
                  <StatusBadge status={m.status} />
                </Td>
                <Td className="whitespace-nowrap">{formatDate(m.created_at)}</Td>
              </tr>
            ))}
            {data && data.items.length === 0 && (
              <tr>
                <Td colSpan={5} className="py-10 text-center text-muted-foreground">
                  No merchants match your filters.
                </Td>
              </tr>
            )}
            {isLoading && (
              <tr>
                <Td colSpan={5} className="py-10 text-center text-muted-foreground">
                  Loading…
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
