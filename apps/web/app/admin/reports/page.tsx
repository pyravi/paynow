"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/form";
import { Table, Td, Th } from "@/components/ui/table";
import { can, useMe } from "@/hooks/use-auth";
import { api, qs } from "@/lib/api";
import { formatPaise } from "@/lib/utils";
import type { OperationsReport } from "@/types/api";

function dateInputValue(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function today(): string {
  return dateInputValue(new Date());
}

function daysAgo(days: number): string {
  const value = new Date();
  value.setDate(value.getDate() - days);
  return dateInputValue(value);
}

export default function OperationalReportsPage() {
  const { data: me } = useMe();
  const [startDate, setStartDate] = useState(daysAgo(29));
  const [endDate, setEndDate] = useState(today());
  const validRange = !!startDate && !!endDate && startDate <= endDate;
  const report = useQuery({
    queryKey: ["operations-report", startDate, endDate],
    queryFn: () =>
      api<OperationsReport>(`/admin/reports/operations${qs({ start_date: startDate, end_date: endDate })}`),
    enabled: can(me, "reports:read") && validRange,
  });

  if (!can(me, "reports:read")) {
    return <p className="text-sm text-muted-foreground">Your role cannot view operational reports.</p>;
  }
  const exportHref = `/api/v1/admin/reports/operations/export${qs({ start_date: startDate, end_date: endDate })}`;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Operational reports</h1>
        <p className="text-sm text-muted-foreground">
          Read-only totals for BBPS activity. Amounts are integer-paise aggregates; reports do not post ledger entries.
        </p>
      </div>
      <Card>
        <CardHeader><CardTitle>Report period</CardTitle></CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3">
          <label className="grid gap-1 text-sm">
            Start date
            <Input type="date" value={startDate} max={endDate || undefined} onChange={(event) => setStartDate(event.target.value)} />
          </label>
          <label className="grid gap-1 text-sm">
            End date
            <Input type="date" value={endDate} min={startDate || undefined} onChange={(event) => setEndDate(event.target.value)} />
          </label>
          <Button
            variant="outline"
            disabled={!validRange || report.isFetching}
            onClick={() => void report.refetch()}
          >
            Refresh report
          </Button>
          <a
            className={`inline-flex h-10 items-center rounded-md border px-4 text-sm font-medium ${validRange ? "hover:bg-accent" : "pointer-events-none opacity-50"}`}
            href={exportHref}
            aria-disabled={!validRange}
          >
            Download CSV
          </a>
          <p className="basis-full text-xs text-muted-foreground">Maximum period: 366 days.</p>
        </CardContent>
      </Card>
      {!validRange && <p role="alert" className="text-sm text-destructive">Choose a valid date range.</p>}
      {report.error && <p role="alert" className="text-sm text-destructive">{report.error.message}</p>}
      {report.isLoading && <p className="text-sm text-muted-foreground">Loading report…</p>}
      {report.data && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard title="Payments" value={report.data.payments.total} detail={`${report.data.payments.by_status.SUCCEEDED ?? 0} succeeded`} />
            <MetricCard title="Payment volume" value={formatPaise(report.data.payments.succeeded_amount_paise)} detail={`Gross: ${formatPaise(report.data.payments.gross_amount_paise)}`} />
            <MetricCard title="Net commissions" value={formatPaise(report.data.payments.net_commission_paise)} detail="Excludes fully refunded payments" />
            <MetricCard title="Reconciliation exceptions" value={report.data.reconciliation.total_exceptions} detail={`${report.data.reconciliation.total_runs} runs · ${report.data.reconciliation.total_lines} rows`} />
          </div>
          <div className="grid gap-4 lg:grid-cols-3">
            <WorkflowCard title="Refunds" report={report.data.refunds} />
            <WorkflowCard title="Disputes" report={report.data.disputes} />
            <WorkflowCard title="Settlements" report={report.data.settlements} />
          </div>
        </div>
      )}
    </div>
  );
}

function MetricCard({ title, value, detail }: { title: string; value: string | number; detail: string }) {
  return (
    <Card>
      <CardHeader><CardTitle className="text-sm font-medium">{title}</CardTitle></CardHeader>
      <CardContent><p className="text-2xl font-semibold">{value}</p><p className="text-xs text-muted-foreground">{detail}</p></CardContent>
    </Card>
  );
}

function WorkflowCard({ title, report }: { title: string; report: OperationsReport["refunds"] }) {
  return (
    <Card>
      <CardHeader><CardTitle>{title}</CardTitle></CardHeader>
      <CardContent className="space-y-3">
        <p className="text-sm">Total records: <strong>{report.total}</strong></p>
        <p className="text-sm">Associated amount: <strong>{formatPaise(report.amount_paise)}</strong></p>
        <Table>
          <thead><tr><Th>Status</Th><Th>Count</Th></tr></thead>
          <tbody>
            {Object.entries(report.by_status).sort(([a], [b]) => a.localeCompare(b)).map(([status, count]) => (
              <tr key={status}><Td>{status}</Td><Td>{count}</Td></tr>
            ))}
            {Object.keys(report.by_status).length === 0 && (
              <tr><Td colSpan={2} className="py-4 text-center text-muted-foreground">No records.</Td></tr>
            )}
          </tbody>
        </Table>
      </CardContent>
    </Card>
  );
}
