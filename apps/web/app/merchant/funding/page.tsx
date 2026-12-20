"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { can, useMe } from "@/hooks/use-auth";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { WorkflowBadge } from "@/components/ui/badge";
import { Table, Td, Th } from "@/components/ui/table";
import { formatDate, formatPaise } from "@/lib/utils";
import type { FundingRequest, Page } from "@/types/api";

export default function MerchantFundingPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [amount, setAmount] = useState("");
  const [utr, setUtr] = useState("");
  const [evidenceFiles, setEvidenceFiles] = useState<Record<string, File>>({});
  const requests = useQuery({
    queryKey: ["my-funding-requests"],
    queryFn: () => api<Page<FundingRequest>>("/merchant/funding-requests?page_size=100"),
  });
  const create = useMutation({
    mutationFn: () =>
      api<FundingRequest>("/merchant/funding-requests", {
        method: "POST",
        body: { amount_rupees: amount, utr },
      }),
    onSuccess: () => {
      setAmount("");
      setUtr("");
      qc.invalidateQueries({ queryKey: ["my-funding-requests"] });
    },
  });
  const uploadEvidence = useMutation({
    mutationFn: async (input: { requestId: string; file: File }) => {
      const body = new FormData();
      body.append("file", input.file);
      return api<FundingRequest>(`/merchant/funding-requests/${input.requestId}/evidence`, {
        method: "POST",
        body,
      });
    },
    onSuccess: (request) => {
      setEvidenceFiles((current) => {
        const next = { ...current };
        delete next[request.id];
        return next;
      });
      qc.invalidateQueries({ queryKey: ["my-funding-requests"] });
    },
  });

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Fund wallet</h1>
        <p className="text-sm text-muted-foreground">
          Register your bank transfer and upload its receipt. Funds are credited only after bank-statement matching,
          approved KYC, and checker approval.
        </p>
      </div>
      {can(me, "funding:request_own") && (
        <Card>
          <CardHeader><CardTitle>Register a transfer</CardTitle></CardHeader>
          <CardContent>
            <form
              className="grid gap-4 sm:grid-cols-3"
              onSubmit={(event) => {
                event.preventDefault();
                create.mutate();
              }}
            >
              <Field label="Amount (INR)" hint="Use up to two decimal places.">
                <Input
                  inputMode="decimal"
                  pattern="^[0-9]+([.][0-9]{1,2})?$"
                  placeholder="1000.00"
                  required
                  value={amount}
                  onChange={(event) => setAmount(event.target.value)}
                />
              </Field>
              <Field label="Bank UTR / reference">
                <Input
                  autoComplete="off"
                  maxLength={35}
                  minLength={6}
                  required
                  value={utr}
                  onChange={(event) => setUtr(event.target.value.toUpperCase())}
                />
              </Field>
              <div className="flex items-end">
                <Button type="submit" disabled={create.isPending}>
                  {create.isPending ? "Submitting…" : "Submit funding request"}
                </Button>
              </div>
            </form>
            {create.error && <p role="alert" className="mt-3 text-sm text-destructive">{create.error.message}</p>}
          </CardContent>
        </Card>
      )}
      {!can(me, "funding:request_own") && (
        <p className="text-sm text-muted-foreground">Your role can view funding requests but cannot create them.</p>
      )}
      <Card>
        <CardHeader><CardTitle>Funding history</CardTitle></CardHeader>
        {requests.error && <p role="alert" className="px-5 pb-3 text-sm text-destructive">{requests.error.message}</p>}
        <Table>
          <thead>
            <tr><Th>UTR</Th><Th>Amount</Th><Th>Status</Th><Th>Requested</Th><Th>Payment evidence</Th><Th>Review note</Th></tr>
          </thead>
          <tbody>
            {requests.data?.items.map((item) => (
              <tr key={item.id}>
                <Td className="font-mono">{item.utr}</Td>
                <Td>{formatPaise(item.amount_paise)}</Td>
                <Td><WorkflowBadge status={item.status} /></Td>
                <Td className="whitespace-nowrap">{formatDate(item.created_at)}</Td>
                <Td>
                  {item.evidence_filename ? (
                    <span>{item.evidence_filename}</span>
                  ) : item.status === "PENDING" && can(me, "funding:request_own") ? (
                    <div className="min-w-52 space-y-2">
                      <Input
                        aria-label={`Payment evidence for ${item.utr}`}
                        accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                        type="file"
                        onChange={(event) => {
                          const file = event.target.files?.[0];
                          setEvidenceFiles((current) => {
                            const next = { ...current };
                            if (file) next[item.id] = file;
                            else delete next[item.id];
                            return next;
                          });
                        }}
                      />
                      <Button
                        size="sm"
                        disabled={!evidenceFiles[item.id] || uploadEvidence.isPending}
                        onClick={() => {
                          const file = evidenceFiles[item.id];
                          if (file) uploadEvidence.mutate({ requestId: item.id, file });
                        }}
                      >
                        {uploadEvidence.isPending ? "Uploading…" : "Upload evidence"}
                      </Button>
                    </div>
                  ) : "—"}
                </Td>
                <Td>{item.review_reason ?? "—"}</Td>
              </tr>
            ))}
            {requests.data && requests.data.items.length === 0 && (
              <tr><Td colSpan={6} className="py-8 text-center text-muted-foreground">No funding requests yet.</Td></tr>
            )}
            {requests.isLoading && <tr><Td colSpan={6} className="py-8 text-center text-muted-foreground">Loading…</Td></tr>}
          </tbody>
        </Table>
        {uploadEvidence.error && <p role="alert" className="px-5 pb-3 text-sm text-destructive">{uploadEvidence.error.message}</p>}
      </Card>
    </div>
  );
}
