"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { can, useMe } from "@/hooks/use-auth";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { Table, Td, Th } from "@/components/ui/table";
import { formatDate } from "@/lib/utils";
import type { Merchant, MerchantStats, MerchantStatus, Page } from "@/types/api";

const tiles: { label: string; key: MerchantStatus | "total"; hint: string }[] = [
  { label: "Total merchants", key: "total", hint: "All registered" },
  { label: "Pending", key: "PENDING", hint: "Awaiting activation" },
  { label: "Active", key: "ACTIVE", hint: "Can transact (later sprints)" },
  { label: "Suspended", key: "SUSPENDED", hint: "Temporarily blocked" },
];

export default function AdminDashboard() {
  const { data: me } = useMe();
  const canRead = can(me, "merchants:read");
  const stats = useQuery({ queryKey: ["merchant-stats"], queryFn: () => api<MerchantStats>("/admin/merchants/stats"), enabled: canRead });
  const recent = useQuery({
    queryKey: ["merchants", { recent: true }],
    queryFn: () => api<Page<Merchant>>("/admin/merchants?page_size=5"),
    enabled: canRead,
  });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Operations dashboard</h1>
        <p className="text-sm text-muted-foreground">Merchant onboarding overview. Funding, ledger and BBPS widgets arrive in later sprints.</p>
      </div>

      {!canRead && <p className="text-sm text-muted-foreground">Your role has no merchant visibility.</p>}

      {canRead && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {tiles.map((t) => (
              <Card key={t.key}>
                <CardContent>
                  <div className="text-sm text-muted-foreground">{t.label}</div>
                  <div className="mt-1 text-3xl font-semibold">
                    {stats.data ? (t.key === "total" ? stats.data.total : (stats.data.by_status[t.key] ?? 0)) : "-"}
                  </div>
                  <div className="mt-1 text-xs text-muted-foreground">{t.hint}</div>
                </CardContent>
              </Card>
            ))}
          </div>

          <Card>
            <CardHeader className="flex items-center justify-between">
              <CardTitle>Recently registered</CardTitle>
              <Link href="/admin/merchants" className="text-sm text-primary">
                View all
              </Link>
            </CardHeader>
            <Table>
              <thead>
                <tr>
                  <Th>Code</Th>
                  <Th>Merchant</Th>
                  <Th>Status</Th>
                  <Th>Registered</Th>
                </tr>
              </thead>
              <tbody>
                {recent.data?.items.map((m) => (
                  <tr key={m.id}>
                    <Td>
                      <Link className="font-medium text-primary" href={`/admin/merchants/${m.id}`}>
                        {m.code}
                      </Link>
                    </Td>
                    <Td>{m.trade_name ?? m.legal_name}</Td>
                    <Td>
                      <StatusBadge status={m.status} />
                    </Td>
                    <Td>{formatDate(m.created_at)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </Card>
        </>
      )}
    </div>
  );
}
