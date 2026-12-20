"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/form";
import { WorkflowBadge } from "@/components/ui/badge";
import { Table, Td, Th } from "@/components/ui/table";
import { can, useMe } from "@/hooks/use-auth";
import { api } from "@/lib/api";
import { formatDate, formatPaise } from "@/lib/utils";
import type { Page, PayoutBeneficiary, PayoutRequest } from "@/types/api";

export default function AdminPayoutsPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [utrs, setUtrs] = useState<Record<string, string>>({});
  const [beneficiaries, setBeneficiaries] = useState<Record<string, PayoutBeneficiary>>({});
  const requests = useQuery({
    queryKey: ["admin-payout-requests"],
    queryFn: () => api<Page<PayoutRequest>>("/admin/payouts?page_size=100"),
  });
  const review = useMutation({
    mutationFn: (input: { requestId: string; decision: "approve" | "reject"; reason?: string }) =>
      api<PayoutRequest>(`/admin/payouts/${input.requestId}/${input.decision}`, {
        method: "POST",
        ...(input.decision === "reject" ? { body: { reason: input.reason } } : {}),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin-payout-requests"] }),
  });
  const confirmPaid = useMutation({
    mutationFn: (requestId: string) =>
      api<PayoutRequest>(`/admin/payouts/${requestId}/paid`, {
        method: "POST",
        body: { bank_utr: utrs[requestId] },
      }),
    onSuccess: () => {
      setUtrs({});
      void qc.invalidateQueries({ queryKey: ["admin-payout-requests"] });
    },
  });
  const reveal = useMutation({
    mutationFn: (requestId: string) => api<PayoutBeneficiary>(`/admin/payouts/${requestId}/beneficiary`),
    onSuccess: (value, requestId) =>
      setBeneficiaries((current) => ({ ...current, [requestId]: value })),
  });
  const canReview = can(me, "payouts:review");
  const canConfirm = can(me, "payouts:confirm");
  const canReveal = can(me, "payouts:beneficiary");

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Merchant payouts</h1>
        <p className="text-sm text-muted-foreground">
          Approve or reject requests. Approved transfers happen outside this portal; record the bank UTR only after
          the transfer is complete. A different authorized operator must confirm the transfer.
        </p>
      </div>
      {(requests.error || review.error || confirmPaid.error || reveal.error) && (
        <p role="alert" className="text-sm text-destructive">
          {[requests.error, review.error, confirmPaid.error, reveal.error].find(Boolean)?.message}
        </p>
      )}
      <Card>
        <Table>
          <thead>
            <tr>
              <Th>Merchant</Th><Th>Amount</Th><Th>Beneficiary</Th><Th>Bank</Th><Th>Status</Th>
              <Th>Bank UTR</Th><Th>Review</Th>
            </tr>
          </thead>
          <tbody>
            {requests.data?.items.map((item) => (
              <tr key={item.id}>
                <Td>
                  <div className="font-medium">{item.merchant_name}</div>
                  <div className="font-mono text-xs text-muted-foreground">{item.merchant_code}</div>
                </Td>
                <Td>{formatPaise(item.amount_paise)}</Td>
                <Td>
                  <div>{item.beneficiary_name} · ••••{item.account_last4}</div>
                  {canReveal && item.status !== "PAID" && item.status !== "REJECTED" && (
                    beneficiaries[item.id] ? (
                      <div className="mt-1 text-xs">
                        <div>Account: {beneficiaries[item.id].account_number}</div>
                        <button
                          className="text-primary underline"
                          onClick={() => setBeneficiaries((current) => {
                            const next = { ...current };
                            delete next[item.id];
                            return next;
                          })}
                        >
                          Hide details
                        </button>
                      </div>
                    ) : (
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={reveal.isPending}
                        onClick={() => reveal.mutate(item.id)}
                      >
                        Reveal bank details
                      </Button>
                    )
                  )}
                </Td>
                <Td className="font-mono">{item.ifsc}</Td>
                <Td><WorkflowBadge status={item.status} /></Td>
                <Td className="font-mono">{item.bank_utr ?? "—"}</Td>
                <Td>
                  {item.status === "PENDING" && canReview && (
                    <div className="min-w-52 space-y-2">
                      <Input
                        aria-label={`Rejection reason for ${item.merchant_code}`}
                        placeholder="Reason required to reject"
                        value={reasons[item.id] ?? ""}
                        onChange={(event) => setReasons((current) => ({ ...current, [item.id]: event.target.value }))}
                      />
                      <div className="flex gap-2">
                        <Button
                          size="sm"
                          disabled={review.isPending}
                          onClick={() => review.mutate({ requestId: item.id, decision: "approve" })}
                        >
                          Approve
                        </Button>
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
                  {item.status === "APPROVED" && canConfirm && (
                    <div className="min-w-48 space-y-2">
                      <Input
                        aria-label={`Bank UTR for ${item.merchant_code}`}
                        placeholder="Completed transfer UTR"
                        minLength={6}
                        maxLength={35}
                        value={utrs[item.id] ?? ""}
                        onChange={(event) =>
                          setUtrs((current) => ({ ...current, [item.id]: event.target.value.toUpperCase() }))
                        }
                      />
                      <Button
                        size="sm"
                        disabled={(utrs[item.id] ?? "").trim().length < 6 || confirmPaid.isPending}
                        onClick={() => confirmPaid.mutate(item.id)}
                      >
                        Record paid
                      </Button>
                    </div>
                  )}
                  {item.review_reason && <p className="mt-1 text-xs text-muted-foreground">{item.review_reason}</p>}
                  <p className="mt-1 text-xs text-muted-foreground">Requested {formatDate(item.created_at)}</p>
                </Td>
              </tr>
            ))}
            {requests.data && requests.data.items.length === 0 && (
              <tr><Td colSpan={7} className="py-10 text-center text-muted-foreground">No payout requests.</Td></tr>
            )}
            {requests.isLoading && <tr><Td colSpan={7} className="py-10 text-center text-muted-foreground">Loading…</Td></tr>}
          </tbody>
        </Table>
      </Card>
    </div>
  );
}
