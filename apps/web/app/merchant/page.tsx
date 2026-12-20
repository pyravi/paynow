"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { useMe } from "@/hooks/use-auth";
import { Card, CardContent } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { merchantNav } from "@/lib/nav";
import { formatPaise } from "@/lib/utils";
import type { Balance, Merchant } from "@/types/api";

const banner: Record<string, string> = {
  PENDING: "Your account is awaiting activation by our operations team. You will be able to transact once it is active.",
  SUSPENDED: "Your account is suspended. Please contact support.",
  CLOSED: "This account is closed.",
};

export default function MerchantDashboard() {
  const { data: me } = useMe();
  const { data: m, error } = useQuery({ queryKey: ["my-merchant"], queryFn: () => api<Merchant>("/merchant/profile") });
  const { data: bal } = useQuery({ queryKey: ["my-balance"], queryFn: () => api<Balance>("/merchant/ledger/balance") });
  const planned = merchantNav.filter((n) => !n.href);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Welcome{me ? `, ${me.full_name.split(" ")[0]}` : ""}</h1>
        {m && (
          <p className="mt-1 flex items-center gap-2 text-sm text-muted-foreground">
            {m.trade_name ?? m.legal_name} <span className="font-mono">{m.code}</span> <StatusBadge status={m.status} />
          </p>
        )}
      </div>
      {error && <p className="text-sm text-destructive">{error.message}</p>}
      {m && banner[m.status] && (
        <p className="rounded-md border border-warning/40 bg-warning/10 px-4 py-3 text-sm">{banner[m.status]}</p>
      )}
      <Card>
        <CardContent>
          <div className="text-sm text-muted-foreground">Available balance</div>
          <div className="mt-1 text-3xl font-semibold text-primary">{bal ? formatPaise(bal.available_paise) : "-"}</div>
          <Link href="/merchant/ledger" className="mt-2 inline-block text-sm font-medium text-primary">
            View ledger statement
          </Link>
        </CardContent>
      </Card>
      <Card>
        <CardContent>
          <h2 className="font-semibold">Complete your profile</h2>
          <p className="mt-1 text-sm text-muted-foreground">Keep your contact and address details up to date.</p>
          <Link href="/merchant/profile" className="mt-3 inline-block text-sm font-medium text-primary">
            Open profile
          </Link>
        </CardContent>
      </Card>
      <div>
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted-foreground">Coming in later sprints</h2>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {planned.map((n) => (
            <div key={n.label} className="rounded-lg border border-dashed bg-card/60 px-4 py-3 text-sm text-muted-foreground">
              {n.label}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
