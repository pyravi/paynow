"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { can, useMe } from "@/hooks/use-auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { WorkflowBadge } from "@/components/ui/badge";
import { Input, Select } from "@/components/ui/form";
import { Table, Td, Th } from "@/components/ui/table";
import { formatDate, formatPaise } from "@/lib/utils";
import type { FundingRequest, Page, StatementLine } from "@/types/api";

export default function AdminFundingPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [selectedLines, setSelectedLines] = useState<Record<string, string>>({});
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const requests = useQuery({
    queryKey: ["admin-funding-requests"],
    queryFn: () => api<Page<FundingRequest>>("/admin/funding/requests?page_size=100"),
  });
  const lines = useQuery({
    queryKey: ["admin-funding-lines"],
    queryFn: () => api<Page<StatementLine>>("/admin/funding/statement-lines?status=UNMATCHED&page_size=100"),
  });
  const upload = useMutation({
    mutationFn: async () => {
      if (!file) throw new Error("Choose a CSV file first.");
      const body = new FormData();
      body.append("file", file);
      return api<{ id: string; line_count: number }>("/admin/funding/statement-imports", { method: "POST", body });
    },
    onSuccess: () => {
      setFile(null);
      qc.invalidateQueries({ queryKey: ["admin-funding-lines"] });
    },
  });
  const match = useMutation({
    mutationFn: (input: { requestId: string; lineId: string }) =>
      api<FundingRequest>("/admin/funding/matches", {
        method: "POST",
        body: { funding_request_id: input.requestId, statement_line_id: input.lineId },
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-funding-lines"] });
      qc.invalidateQueries({ queryKey: ["admin-funding-requests"] });
    },
  });
  const review = useMutation({
    mutationFn: (input: { requestId: string; decision: "approve" | "reject"; reason?: string }) =>
      api<FundingRequest>(`/admin/funding/requests/${input.requestId}/${input.decision}`, {
        method: "POST",
        ...(input.decision === "reject" ? { body: { reason: input.reason } } : {}),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin-funding-requests"] });
      qc.invalidateQueries({ queryKey: ["admin-funding-lines"] });
    },
  });
  const canImport = can(me, "funding:import");
  const canMatch = can(me, "funding:match");
  const canReview = can(me, "funding:review");

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Funding and reconciliation</h1>
        <p className="text-sm text-muted-foreground">Import statements, match UTRs, then approve matched requests with a separate checker.</p>
      </div>
      {canImport && (
        <Card>
          <CardHeader><CardTitle>Import bank statement</CardTitle></CardHeader>
          <CardContent>
            <p className="mb-3 text-sm text-muted-foreground">
              CSV columns must be transaction_date,amount,utr,description (ISO date and INR amount).
            </p>
            <form
              className="flex flex-wrap items-center gap-3"
              onSubmit={(event) => {
                event.preventDefault();
                upload.mutate();
              }}
            >
              <Input
                aria-label="Bank statement CSV"
                accept=".csv,text/csv"
                required
                type="file"
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              />
              <Button type="submit" disabled={!file || upload.isPending}>
                {upload.isPending ? "Importing…" : "Import statement"}
              </Button>
            </form>
            {upload.error && <p role="alert" className="mt-3 text-sm text-destructive">{upload.error.message}</p>}
            {upload.data && <p role="status" className="mt-3 text-sm text-success">Imported {upload.data.line_count} bank line(s).</p>}
          </CardContent>
        </Card>
      )}
      {!canMatch && !canReview && <p className="text-sm text-muted-foreground">Your role can view but cannot process funding.</p>}
      {(requests.error || lines.error || match.error || review.error) && (
        <p role="alert" className="text-sm text-destructive">
          {[requests.error, lines.error, match.error, review.error].find(Boolean)?.message}
        </p>
      )}
      <Card>
        <CardHeader><CardTitle>Funding requests</CardTitle></CardHeader>
        <Table>
          <thead>
            <tr>
              <Th>Merchant</Th><Th>UTR</Th><Th>Amount</Th><Th>Status</Th><Th>Requested</Th>
              <Th>Payment proof</Th><Th>Reconcile / review</Th>
            </tr>
          </thead>
          <tbody>
            {requests.data?.items.map((item) => {
              const candidates = (lines.data?.items ?? []).filter(
                (line) => line.utr === item.utr && line.amount_paise === item.amount_paise,
              );
              return (
                <tr key={item.id}>
                  <Td>
                    <div className="font-medium">{item.merchant_name}</div>
                    <div className="font-mono text-xs text-muted-foreground">{item.merchant_code}</div>
                  </Td>
                  <Td className="font-mono">{item.utr}</Td>
                  <Td>{formatPaise(item.amount_paise)}</Td>
                  <Td><WorkflowBadge status={item.status} /></Td>
                  <Td className="whitespace-nowrap">{formatDate(item.created_at)}</Td>
                  <Td>
                    {item.evidence_filename ? (
                      <a
                        className="text-primary underline"
                        href={`/api/v1/admin/funding/requests/${item.id}/evidence`}
                        download={item.evidence_filename}
                      >
                        Download proof
                      </a>
                    ) : <span className="text-muted-foreground">Not uploaded</span>}
                  </Td>
                  <Td>
                    {item.status === "PENDING" && canMatch && (
                      <div className="flex min-w-56 gap-2">
                        <Select
                          aria-label={`Matching bank line for ${item.utr}`}
                          value={selectedLines[item.id] ?? ""}
                          onChange={(event) => setSelectedLines((current) => ({ ...current, [item.id]: event.target.value }))}
                        >
                          <option value="">Select matching bank line</option>
                          {candidates.map((line) => (
                            <option key={line.id} value={line.id}>{line.transaction_date} · {line.utr}</option>
                          ))}
                        </Select>
                        <Button
                          size="sm"
                          disabled={!selectedLines[item.id] || match.isPending}
                          onClick={() => match.mutate({ requestId: item.id, lineId: selectedLines[item.id] })}
                        >
                          Match
                        </Button>
                      </div>
                    )}
                    {(item.status === "PENDING" || item.status === "MATCHED") && canReview && (
                      <div className="min-w-52 space-y-2">
                        <Input
                          aria-label={`Rejection reason for ${item.utr}`}
                          placeholder="Reason required to reject"
                          value={reasons[item.id] ?? ""}
                          onChange={(event) => setReasons((current) => ({ ...current, [item.id]: event.target.value }))}
                        />
                        <div className="flex gap-2">
                          {item.status === "MATCHED" && (
                            <Button
                              size="sm"
                              disabled={review.isPending}
                              onClick={() => review.mutate({ requestId: item.id, decision: "approve" })}
                            >
                              Approve
                            </Button>
                          )}
                          <Button
                            size="sm"
                            variant="destructive"
                            disabled={review.isPending || (reasons[item.id] ?? "").trim().length < 5}
                            onClick={() =>
                              review.mutate({
                                requestId: item.id,
                                decision: "reject",
                                reason: (reasons[item.id] ?? "").trim(),
                              })
                            }
                          >
                            Reject
                          </Button>
                        </div>
                      </div>
                    )}
                    {item.review_reason && <p className="text-xs text-muted-foreground">{item.review_reason}</p>}
                    {!canMatch && !canReview && "—"}
                  </Td>
                </tr>
              );
            })}
            {requests.data && requests.data.items.length === 0 && (
              <tr><Td colSpan={7} className="py-10 text-center text-muted-foreground">No funding requests.</Td></tr>
            )}
            {requests.isLoading && <tr><Td colSpan={7} className="py-10 text-center text-muted-foreground">Loading…</Td></tr>}
          </tbody>
        </Table>
      </Card>

      <Card>
        <CardHeader><CardTitle>Unmatched bank statement lines</CardTitle></CardHeader>
        <Table>
          <thead><tr><Th>Date</Th><Th>UTR</Th><Th>Amount</Th><Th>Description</Th></tr></thead>
          <tbody>
            {lines.data?.items.map((line) => (
              <tr key={line.id}>
                <Td>{line.transaction_date}</Td>
                <Td className="font-mono">{line.utr}</Td>
                <Td>{formatPaise(line.amount_paise)}</Td>
                <Td>{line.description || "—"}</Td>
              </tr>
            ))}
            {lines.data && lines.data.items.length === 0 && (
              <tr><Td colSpan={4} className="py-8 text-center text-muted-foreground">No unmatched statement lines.</Td></tr>
            )}
          </tbody>
        </Table>
      </Card>
    </div>
  );
}
