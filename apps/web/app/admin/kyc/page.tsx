"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { can, useMe } from "@/hooks/use-auth";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Textarea } from "@/components/ui/form";
import { Table, Td, Th } from "@/components/ui/table";
import { formatDate } from "@/lib/utils";
import type { KycCase, Page } from "@/types/api";

export default function AdminKycPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [notes, setNotes] = useState<Record<string, string>>({});
  const cases = useQuery({
    queryKey: ["admin-kyc-cases"],
    queryFn: () => api<Page<KycCase>>("/admin/kyc/cases?page_size=100"),
  });
  const review = useMutation({
    mutationFn: (input: { caseId: string; decision: "APPROVED" | "REJECTED"; reason?: string }) =>
      api<KycCase>(`/admin/kyc/cases/${input.caseId}/review`, {
        method: "POST",
        body: { decision: input.decision, reason: input.reason },
      }),
    onSuccess: (value) => {
      setNotes((current) => ({ ...current, [value.id]: "" }));
      qc.invalidateQueries({ queryKey: ["admin-kyc-cases"] });
      qc.invalidateQueries({ queryKey: ["merchant-kyc", value.merchant_id] });
    },
  });
  const comment = useMutation({
    mutationFn: (input: { caseId: string; comment: string }) =>
      api<KycCase>(`/admin/kyc/cases/${input.caseId}/comment`, {
        method: "POST",
        body: { comment: input.comment },
      }),
    onSuccess: (value) => {
      setNotes((current) => ({ ...current, [value.id]: "" }));
      qc.invalidateQueries({ queryKey: ["admin-kyc-cases"] });
      qc.invalidateQueries({ queryKey: ["merchant-kyc", value.merchant_id] });
    },
  });
  const allowed = can(me, "kyc:review");

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Merchant KYC</h1>
        <p className="text-sm text-muted-foreground">Review business details and securely download submitted evidence.</p>
      </div>
      {!allowed && <p className="text-sm text-muted-foreground">Your role can view but cannot review KYC cases.</p>}
      {cases.error && <p role="alert" className="text-sm text-destructive">{cases.error.message}</p>}
      {review.error && <p role="alert" className="text-sm text-destructive">{review.error.message}</p>}
      {comment.error && <p role="alert" className="text-sm text-destructive">{comment.error.message}</p>}
      <Card>
        <Table>
          <thead>
            <tr>
              <Th>Merchant</Th><Th>PAN</Th><Th>GSTIN</Th><Th>Status</Th><Th>Evidence</Th><Th>Submitted</Th><Th>Review</Th>
            </tr>
          </thead>
          <tbody>
            {cases.data?.items.map((item) => (
              <tr key={item.id}>
                <Td>
                  <div className="font-medium">{item.merchant_name}</div>
                  <div className="font-mono text-xs text-muted-foreground">{item.merchant_code} · v{item.version}</div>
                </Td>
                <Td>••••{item.pan_last4}</Td>
                <Td>{item.gstin ?? "—"}</Td>
                <Td>{item.status}</Td>
                <Td>
                  <ul className="space-y-1">
                    {item.evidence.map((doc) => (
                      <li key={doc.id}>
                        <a
                          className="text-primary underline"
                          href={`/api/v1/admin/kyc/evidence/${doc.id}`}
                          download={doc.filename}
                        >
                          {doc.document_type.replaceAll("_", " ")}
                        </a>
                      </li>
                    ))}
                    {item.evidence.length === 0 && <li className="text-muted-foreground">No files</li>}
                  </ul>
                </Td>
                <Td className="whitespace-nowrap">{item.submitted_at ? formatDate(item.submitted_at) : "—"}</Td>
                <Td>
                  {allowed && item.status === "PENDING" ? (
                    <div className="min-w-52 space-y-2">
                      {item.review_reason && (
                        <p className="text-xs text-muted-foreground">
                          Latest merchant note: {item.review_reason}
                        </p>
                      )}
                      <Textarea
                        aria-label={`Note for ${item.merchant_name}`}
                        maxLength={500}
                        placeholder="Optional approval note; required for rejection or comment"
                        rows={2}
                        value={notes[item.id] ?? ""}
                        onChange={(event) => setNotes((current) => ({ ...current, [item.id]: event.target.value }))}
                      />
                      <div className="flex gap-2">
                        <Button
                          size="sm"
                          disabled={review.isPending || comment.isPending}
                          onClick={() =>
                            review.mutate({
                              caseId: item.id,
                              decision: "APPROVED",
                              reason: (notes[item.id] ?? "").trim() || undefined,
                            })
                          }
                        >
                          Approve
                        </Button>
                        <Button
                          size="sm"
                          variant="destructive"
                          disabled={review.isPending || comment.isPending || (notes[item.id] ?? "").trim().length < 5}
                          onClick={() =>
                            review.mutate({
                              caseId: item.id,
                              decision: "REJECTED",
                              reason: (notes[item.id] ?? "").trim(),
                            })
                          }
                        >
                          Reject
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={review.isPending || comment.isPending || (notes[item.id] ?? "").trim().length < 5}
                          onClick={() => comment.mutate({ caseId: item.id, comment: (notes[item.id] ?? "").trim() })}
                        >
                          Comment
                        </Button>
                      </div>
                    </div>
                  ) : item.review_reason ? (
                    <span className="text-xs text-muted-foreground">{item.review_reason}</span>
                  ) : (
                    "—"
                  )}
                </Td>
              </tr>
            ))}
            {cases.data && cases.data.items.length === 0 && (
              <tr><Td colSpan={7} className="py-10 text-center text-muted-foreground">No KYC submissions.</Td></tr>
            )}
            {cases.isLoading && <tr><Td colSpan={7} className="py-10 text-center text-muted-foreground">Loading…</Td></tr>}
          </tbody>
        </Table>
      </Card>
    </div>
  );
}
