"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { WorkflowBadge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/form";
import { Table, Td, Th } from "@/components/ui/table";
import { can, useMe } from "@/hooks/use-auth";
import { api } from "@/lib/api";
import { formatDate, formatPaise } from "@/lib/utils";
import type { Page, ReconciliationLine, ReconciliationRun } from "@/types/api";

export default function AdminReconciliationPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [runId, setRunId] = useState("");

  const runs = useQuery({
    queryKey: ["reconciliation-runs"],
    queryFn: () => api<Page<ReconciliationRun>>("/admin/reconciliation/runs?page_size=100"),
    enabled: can(me, "reconciliation:read"),
  });
  const lines = useQuery({
    queryKey: ["reconciliation-lines", runId],
    queryFn: () => api<Page<ReconciliationLine>>(`/admin/reconciliation/runs/${runId}/lines?page_size=500`),
    enabled: !!runId,
  });
  const upload = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error("Choose a provider statement CSV.");
      const body = new FormData();
      body.append("file", file);
      return api<ReconciliationRun>("/admin/reconciliation/imports", { method: "POST", body });
    },
    onSuccess: (run) => {
      setFile(null);
      setRunId(run.id);
      void qc.invalidateQueries({ queryKey: ["reconciliation-runs"] });
      void qc.invalidateQueries({ queryKey: ["reconciliation-lines"] });
    },
  });

  const canImport = can(me, "reconciliation:import");
  if (!can(me, "reconciliation:read")) {
    return <p className="text-sm text-muted-foreground">Your role cannot view reconciliation runs.</p>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Provider reconciliation</h1>
        <p className="text-sm text-muted-foreground">
          Imports compare normalized provider rows with local payment records and report exceptions; they do not alter payment states or ledger balances.
        </p>
      </div>
      {runs.error && <p role="alert" className="text-sm text-destructive">{runs.error.message}</p>}
      {lines.error && <p role="alert" className="text-sm text-destructive">{lines.error.message}</p>}
      {upload.error && <p role="alert" className="text-sm text-destructive">{upload.error.message}</p>}

      {canImport && (
        <Card>
          <CardHeader><CardTitle>Import normalized provider CSV</CardTitle></CardHeader>
          <CardContent>
            <p className="mb-3 text-sm text-muted-foreground">
              Exact headers: <code>provider_reference,status,amount,transaction_date</code>. Status is SUCCESS, FAILED or UNKNOWN; date is ISO format and amount is INR.
            </p>
            <form
              className="flex flex-wrap items-center gap-3"
              onSubmit={(event) => {
                event.preventDefault();
                upload.mutate();
              }}
            >
              <Input
                aria-label="Provider reconciliation CSV"
                accept=".csv,text/csv"
                type="file"
                required
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              />
              <Button type="submit" disabled={!file || upload.isPending}>
                {upload.isPending ? "Reconciling…" : "Import and compare"}
              </Button>
            </form>
            {upload.data && (
              <p role="status" className="mt-3 text-sm">
                Imported {upload.data.line_count} row(s); {upload.data.exception_count} exception(s).
              </p>
            )}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader><CardTitle>Reconciliation runs</CardTitle></CardHeader>
        <Table>
          <thead><tr><Th>Created</Th><Th>File</Th><Th>Rows</Th><Th>Exceptions</Th><Th>Action</Th></tr></thead>
          <tbody>
            {runs.data?.items.map((run) => (
              <tr key={run.id}>
                <Td>{formatDate(run.created_at)}</Td><Td>{run.filename}</Td><Td>{run.line_count}</Td>
                <Td><WorkflowBadge status={run.exception_count ? "OPEN" : "MATCHED"} /> {run.exception_count}</Td>
                <Td><Button size="sm" variant="outline" onClick={() => setRunId(run.id)}>View details</Button></Td>
              </tr>
            ))}
            {runs.data?.items.length === 0 && <tr><Td colSpan={5} className="py-8 text-center text-muted-foreground">No reconciliation imports yet.</Td></tr>}
          </tbody>
        </Table>
      </Card>

      {runId && (
        <Card>
          <CardHeader><CardTitle>Run exceptions and matches</CardTitle></CardHeader>
          <Table>
            <thead><tr><Th>Provider reference</Th><Th>Provider status</Th><Th>Amount</Th><Th>Date</Th><Th>Result</Th><Th>Details</Th></tr></thead>
            <tbody>
              {lines.data?.items.map((line) => (
                <tr key={line.id}>
                  <Td className="font-mono text-xs">{line.provider_reference}</Td>
                  <Td>{line.provider_status}</Td><Td>{formatPaise(line.amount_paise)}</Td><Td>{line.transaction_date}</Td>
                  <Td><WorkflowBadge status={line.result} /></Td><Td>{line.detail}</Td>
                </tr>
              ))}
              {lines.data?.items.length === 0 && <tr><Td colSpan={6} className="py-8 text-center text-muted-foreground">This run has no rows.</Td></tr>}
            </tbody>
          </Table>
        </Card>
      )}
    </div>
  );
}
