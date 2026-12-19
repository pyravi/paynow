"use client";

import { useState } from "react";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { api, qs } from "@/lib/api";
import { can, useMe } from "@/hooks/use-auth";
import { Card } from "@/components/ui/card";
import { Select } from "@/components/ui/form";
import { Pagination } from "@/components/pagination";
import { AuditTable } from "@/features/merchants/audit-table";
import type { AuditLog, Page } from "@/types/api";

const PAGE_SIZE = 25;

export default function AuditLogsPage() {
  const { data: me } = useMe();
  const [entity, setEntity] = useState("");
  const [page, setPage] = useState(1);
  const allowed = can(me, "audit:read");

  const { data, error } = useQuery({
    queryKey: ["audit", { entity, page }],
    queryFn: () => api<Page<AuditLog>>(`/admin/audit-logs${qs({ entity_type: entity, page, page_size: PAGE_SIZE })}`),
    enabled: allowed,
    placeholderData: keepPreviousData,
  });

  if (me && !allowed) return <p className="text-sm text-muted-foreground">Your role cannot view audit logs.</p>;

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Audit logs</h1>
        <p className="text-sm text-muted-foreground">Append-only record of sign-ins and administrative changes.</p>
      </div>
      <Card>
        <div className="border-b p-4">
          <Select
            className="w-52"
            aria-label="Filter by entity"
            value={entity}
            onChange={(e) => {
              setEntity(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All entities</option>
            <option value="merchant">Merchants</option>
            <option value="user">Users and sign-ins</option>
          </Select>
        </div>
        {error && <p className="p-4 text-sm text-destructive">{error.message}</p>}
        <AuditTable items={data?.items ?? []} />
        {data && <Pagination page={page} pageSize={PAGE_SIZE} total={data.total} onPage={setPage} />}
      </Card>
    </div>
  );
}
