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
import type {
  BbpsPayment,
  CommissionRate,
  Dispute,
  Page,
  ProviderSettlement,
  RefundRequest,
} from "@/types/api";

function toPaise(rupees: string): number {
  const [whole, fraction = ""] = rupees.split(".");
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}

export default function AdminBbpsPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [rates, setRates] = useState<Record<string, string>>({});
  const [amount, setAmount] = useState("");
  const [settlementKey, setSettlementKey] = useState("");
  const [utrs, setUtrs] = useState<Record<string, string>>({});
  const [rejectReasons, setRejectReasons] = useState<Record<string, string>>({});

  const payments = useQuery({
    queryKey: ["admin-bbps-payments"],
    queryFn: () => api<Page<BbpsPayment>>("/admin/bbps/payments?page_size=100"),
  });
  const commissionRates = useQuery({
    queryKey: ["commission-rates"],
    queryFn: () => api<{ items: CommissionRate[] }>("/admin/commissions/rates"),
  });
  const refunds = useQuery({
    queryKey: ["admin-refunds"],
    queryFn: () => api<Page<RefundRequest>>("/admin/refunds?page_size=100"),
  });
  const disputes = useQuery({
    queryKey: ["admin-disputes"],
    queryFn: () => api<Page<Dispute>>("/admin/disputes?page_size=100"),
  });
  const settlements = useQuery({
    queryKey: ["provider-settlements"],
    queryFn: () => api<Page<ProviderSettlement>>("/admin/settlements?page_size=100"),
  });

  const updateRate = useMutation({
    mutationFn: (billerCode: string) =>
      api<CommissionRate>(`/admin/commissions/rates/${billerCode}`, {
        method: "PUT",
        body: { rate_bps: Number(rates[billerCode]) },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["commission-rates"] }),
  });
  const inquire = useMutation({
    mutationFn: (paymentId: string) =>
      api<BbpsPayment>(`/admin/bbps/payments/${paymentId}/inquire`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["admin-bbps-payments"] }),
  });
  const refundAction = useMutation({
    mutationFn: (input: { id: string; decision: "approve" | "reject" | "inquire" }) =>
      api<RefundRequest>(`/admin/refunds/${input.id}/${input.decision}`, {
        method: "POST",
        ...(input.decision === "reject" ? { body: { reason: rejectReasons[input.id] } } : {}),
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["admin-refunds"] });
      void qc.invalidateQueries({ queryKey: ["admin-bbps-payments"] });
    },
  });
  const disputeReview = useMutation({
    mutationFn: (input: { item: Dispute; decision: "RESOLVED" | "REJECTED" }) =>
      api<Dispute>(`/admin/disputes/${input.item.id}/review`, {
        method: "POST",
        body: {
          decision: input.decision,
          note: rejectReasons[input.item.id] || (input.decision === "RESOLVED" ? "Reviewed; no ledger change" : ""),
        },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["admin-disputes"] }),
  });
  const createSettlement = useMutation({
    mutationFn: (key: string) =>
      api<ProviderSettlement>("/admin/settlements", {
        method: "POST",
        body: { amount_paise: toPaise(amount), idempotency_key: key },
      }),
    onSuccess: () => {
      setAmount("");
      setSettlementKey("");
      void qc.invalidateQueries({ queryKey: ["provider-settlements"] });
    },
  });
  const settleAction = useMutation({
    mutationFn: (input: { item: ProviderSettlement; decision: "confirm" | "reject" }) =>
      api<ProviderSettlement>(`/admin/settlements/${input.item.id}/${input.decision}`, {
        method: "POST",
        body: input.decision === "confirm"
          ? { bank_utr: utrs[input.item.id] }
          : { reason: rejectReasons[input.item.id] },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["provider-settlements"] }),
  });

  const canRead = can(me, "bbps:read");
  const canManageCommission = can(me, "commissions:manage");
  const canReviewRefunds = can(me, "refunds:review");
  const canReviewDisputes = can(me, "disputes:review");
  const canRequestSettlement = can(me, "settlements:request");
  const canReviewSettlement = can(me, "settlements:review");
  const errors = [
    payments.error,
    commissionRates.error,
    refunds.error,
    disputes.error,
    settlements.error,
    updateRate.error,
    inquire.error,
    refundAction.error,
    disputeReview.error,
    createSettlement.error,
    settleAction.error,
  ].filter(Boolean);

  if (!canRead) {
    return <p className="text-sm text-muted-foreground">Your role cannot view BBPS operations.</p>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">BBPS money operations</h1>
        <p className="text-sm text-muted-foreground">
          The mock provider is for development only. Verify external payout evidence before a checker confirms a settlement.
        </p>
      </div>
      {errors[0] && <p role="alert" className="text-sm text-destructive">{errors[0].message}</p>}

      <Card>
        <CardHeader><CardTitle>Payments</CardTitle></CardHeader>
        <Table>
          <thead><tr><Th>Date</Th><Th>Biller</Th><Th>Amount</Th><Th>Commission</Th><Th>Provider reference</Th><Th>Status</Th><Th>Action</Th></tr></thead>
          <tbody>
            {payments.data?.items.map((item) => (
              <tr key={item.id}>
                <Td>{formatDate(item.created_at)}</Td><Td>{item.biller_name}</Td>
                <Td>{formatPaise(item.amount_paise)}</Td><Td>{formatPaise(item.commission_paise)}</Td>
                <Td className="font-mono text-xs">{item.provider_reference ?? "—"}</Td>
                <Td><WorkflowBadge status={item.status} /></Td>
                <Td>
                  {(item.status === "UNKNOWN" || item.status === "PENDING") && (
                    <Button size="sm" variant="outline" disabled={inquire.isPending} onClick={() => inquire.mutate(item.id)}>
                      Inquire
                    </Button>
                  )}
                </Td>
              </tr>
            ))}
            {payments.data?.items.length === 0 && <tr><Td colSpan={7} className="py-8 text-center text-muted-foreground">No BBPS payments.</Td></tr>}
          </tbody>
        </Table>
      </Card>

      <Card>
        <CardHeader><CardTitle>Per-biller commission (basis points)</CardTitle></CardHeader>
        <Table>
          <thead><tr><Th>Biller</Th><Th>Current rate</Th><Th>New rate</Th><Th>Action</Th></tr></thead>
          <tbody>
            {commissionRates.data?.items.map((item) => (
              <tr key={item.biller_code}>
                <Td>{item.biller_name}<div className="text-xs text-muted-foreground">{item.biller_code}</div></Td>
                <Td>{(item.rate_bps / 100).toFixed(2)}%</Td>
                <Td>
                  <Input
                    aria-label={`New commission basis points for ${item.biller_name}`}
                    type="number"
                    min={0}
                    max={10000}
                    step={1}
                    className="max-w-36"
                    value={rates[item.biller_code] ?? String(item.rate_bps)}
                    onChange={(event) => setRates((current) => ({ ...current, [item.biller_code]: event.target.value }))}
                  />
                </Td>
                <Td>
                  {canManageCommission && (
                    <Button
                      size="sm"
                      disabled={updateRate.isPending || rates[item.biller_code] === undefined}
                      onClick={() => updateRate.mutate(item.biller_code)}
                    >
                      Save
                    </Button>
                  )}
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
        <CardContent><p className="text-xs text-muted-foreground">Rates start at 0 bps. Changes apply only to new payments.</p></CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Refund requests</CardTitle></CardHeader>
        <Table>
          <thead><tr><Th>Payment</Th><Th>Reason</Th><Th>Status</Th><Th>Review</Th></tr></thead>
          <tbody>
            {refunds.data?.items.map((item) => (
              <tr key={item.id}>
                <Td className="font-mono text-xs">{item.payment_id}</Td><Td>{item.reason}</Td>
                <Td><WorkflowBadge status={item.status} /></Td>
                <Td>
                  {canReviewRefunds && (
                    <div className="space-y-2">
                      {(item.status === "UNKNOWN" || item.status === "PROCESSING") && (
                        <Button size="sm" variant="outline" disabled={refundAction.isPending} onClick={() => refundAction.mutate({ id: item.id, decision: "inquire" })}>Inquire</Button>
                      )}
                      {item.status === "PENDING" && (
                        <>
                          <Input
                            aria-label={`Refund rejection reason for ${item.id}`}
                            placeholder="Reason required to reject"
                            value={rejectReasons[item.id] ?? ""}
                            onChange={(event) => setRejectReasons((current) => ({ ...current, [item.id]: event.target.value }))}
                          />
                          <div className="flex gap-2">
                            <Button size="sm" disabled={refundAction.isPending} onClick={() => refundAction.mutate({ id: item.id, decision: "approve" })}>Approve full refund</Button>
                            <Button
                              size="sm"
                              variant="destructive"
                              disabled={(rejectReasons[item.id] ?? "").trim().length < 5 || refundAction.isPending}
                              onClick={() => refundAction.mutate({ id: item.id, decision: "reject" })}
                            >
                              Reject
                            </Button>
                          </div>
                        </>
                      )}
                    </div>
                  )}
                </Td>
              </tr>
            ))}
            {refunds.data?.items.length === 0 && <tr><Td colSpan={4} className="py-8 text-center text-muted-foreground">No refund requests.</Td></tr>}
          </tbody>
        </Table>
      </Card>

      <Card>
        <CardHeader><CardTitle>Disputes (tracking only)</CardTitle></CardHeader>
        <Table>
          <thead><tr><Th>Payment</Th><Th>Reason</Th><Th>Status</Th><Th>Review</Th></tr></thead>
          <tbody>
            {disputes.data?.items.map((item) => (
              <tr key={item.id}>
                <Td className="font-mono text-xs">{item.payment_id}</Td><Td>{item.reason}</Td>
                <Td><WorkflowBadge status={item.status} /></Td>
                <Td>
                  {canReviewDisputes && item.status === "OPEN" && (
                    <div className="flex gap-2">
                      <Button size="sm" disabled={disputeReview.isPending} onClick={() => disputeReview.mutate({ item, decision: "RESOLVED" })}>Resolve</Button>
                      <Button size="sm" variant="destructive" disabled={disputeReview.isPending} onClick={() => disputeReview.mutate({ item, decision: "REJECTED" })}>Reject</Button>
                    </div>
                  )}
                </Td>
              </tr>
            ))}
            {disputes.data?.items.length === 0 && <tr><Td colSpan={4} className="py-8 text-center text-muted-foreground">No disputes.</Td></tr>}
          </tbody>
        </Table>
        <CardContent><p className="text-xs text-muted-foreground">Resolving a dispute never changes ledger balances. Use the separate refund workflow when applicable.</p></CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Provider settlements</CardTitle></CardHeader>
        {canRequestSettlement && (
          <CardContent>
            <form
              className="flex flex-wrap items-end gap-3"
              onSubmit={(event) => {
                event.preventDefault();
                const key = settlementKey || crypto.randomUUID();
                setSettlementKey(key);
                createSettlement.mutate(key);
              }}
            >
              <label className="space-y-1 text-sm">
                <span className="font-medium">Amount (INR)</span>
                <Input
                  required
                  inputMode="decimal"
                  pattern="^[0-9]+([.][0-9]{1,2})?$"
                  value={amount}
                  onChange={(event) => setAmount(event.target.value)}
                />
              </label>
              <Button type="submit" disabled={!amount || createSettlement.isPending}>
                {createSettlement.isPending ? "Submitting…" : "Request settlement"}
              </Button>
            </form>
          </CardContent>
        )}
        <Table>
          <thead><tr><Th>Date</Th><Th>Amount</Th><Th>Status</Th><Th>Bank UTR</Th><Th>Action</Th></tr></thead>
          <tbody>
            {settlements.data?.items.map((item) => (
              <tr key={item.id}>
                <Td>{formatDate(item.created_at)}</Td><Td>{formatPaise(item.amount_paise)}</Td>
                <Td><WorkflowBadge status={item.status} /></Td><Td className="font-mono">{item.bank_utr ?? "—"}</Td>
                <Td>
                  {canReviewSettlement && item.status === "PENDING" && item.requested_by !== me?.id && (
                    <div className="min-w-52 space-y-2">
                      <Input
                        aria-label={`Bank UTR for settlement ${item.id}`}
                        placeholder="Payout bank UTR"
                        value={utrs[item.id] ?? ""}
                        onChange={(event) => setUtrs((current) => ({ ...current, [item.id]: event.target.value }))}
                      />
                      <Button
                        size="sm"
                        disabled={(utrs[item.id] ?? "").trim().length < 6 || settleAction.isPending}
                        onClick={() => settleAction.mutate({ item, decision: "confirm" })}
                      >
                        Confirm completed payout
                      </Button>
                      <Input
                        aria-label={`Settlement rejection reason for ${item.id}`}
                        placeholder="Reason required to reject"
                        value={rejectReasons[item.id] ?? ""}
                        onChange={(event) => setRejectReasons((current) => ({ ...current, [item.id]: event.target.value }))}
                      />
                      <Button
                        size="sm"
                        variant="destructive"
                        disabled={(rejectReasons[item.id] ?? "").trim().length < 5 || settleAction.isPending}
                        onClick={() => settleAction.mutate({ item, decision: "reject" })}
                      >
                        Reject request
                      </Button>
                    </div>
                  )}
                </Td>
              </tr>
            ))}
            {settlements.data?.items.length === 0 && <tr><Td colSpan={5} className="py-8 text-center text-muted-foreground">No provider settlement requests.</Td></tr>}
          </tbody>
        </Table>
        <CardContent><p className="text-xs text-muted-foreground">Checker confirmation posts debit SYS:PROVIDER_PAYABLE / credit SYS:FUNDING_CLEARING. Verify that the external transfer already completed.</p></CardContent>
      </Card>
    </div>
  );
}
