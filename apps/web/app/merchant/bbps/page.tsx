"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { WorkflowBadge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/form";
import { Table, Td, Th } from "@/components/ui/table";
import { can, useMe } from "@/hooks/use-auth";
import { api, qs } from "@/lib/api";
import { formatDate, formatPaise } from "@/lib/utils";
import type {
  BbpsPayment,
  Biller,
  BillFetch,
  CommissionRecord,
  Dispute,
  Page,
  RefundRequest,
} from "@/types/api";

export default function MerchantBbpsPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [category, setCategory] = useState("");
  const [billerCode, setBillerCode] = useState("");
  const [customerReference, setCustomerReference] = useState("");
  const [bill, setBill] = useState<BillFetch | null>(null);
  const [idempotencyKey, setIdempotencyKey] = useState("");
  const [refundReasons, setRefundReasons] = useState<Record<string, string>>({});
  const [disputeReasons, setDisputeReasons] = useState<Record<string, string>>({});

  const categories = useQuery({
    queryKey: ["bbps-categories"],
    queryFn: () => api<string[]>("/merchant/bbps/categories"),
  });
  const billers = useQuery({
    queryKey: ["bbps-billers", category],
    queryFn: () => api<Biller[]>(`/merchant/bbps/billers${qs({ category })}`),
  });
  const payments = useQuery({
    queryKey: ["merchant-bbps-payments"],
    queryFn: () => api<Page<BbpsPayment>>("/merchant/bbps/payments?page_size=100"),
  });
  const commissions = useQuery({
    queryKey: ["merchant-commissions"],
    queryFn: () => api<Page<CommissionRecord>>("/merchant/commissions?page_size=100"),
  });
  const refunds = useQuery({
    queryKey: ["merchant-refunds"],
    queryFn: () => api<Page<RefundRequest>>("/merchant/refunds?page_size=100"),
  });
  const disputes = useQuery({
    queryKey: ["merchant-disputes"],
    queryFn: () => api<Page<Dispute>>("/merchant/disputes?page_size=100"),
  });
  const canPay = can(me, "bbps:pay_own");
  const canRefund = can(me, "refunds:request_own");
  const canDispute = can(me, "disputes:open_own");

  const fetchBill = useMutation({
    mutationFn: () =>
      api<BillFetch>("/merchant/bbps/bill-fetches", {
        method: "POST",
        body: { biller_code: billerCode, customer_reference: customerReference },
      }),
    onSuccess: (result) => {
      setBill(result);
      setIdempotencyKey("");
    },
  });
  const pay = useMutation({
    mutationFn: (key: string) =>
      api<BbpsPayment>("/merchant/bbps/payments", {
        method: "POST",
        body: { bill_fetch_id: bill?.id, customer_reference: customerReference, idempotency_key: key },
      }),
    onSuccess: () => {
      setBill(null);
      setIdempotencyKey("");
      void qc.invalidateQueries({ queryKey: ["merchant-bbps-payments"] });
      void qc.invalidateQueries({ queryKey: ["my-balance"] });
      void qc.invalidateQueries({ queryKey: ["my-statement"] });
      void qc.invalidateQueries({ queryKey: ["merchant-commissions"] });
    },
  });
  const inquire = useMutation({
    mutationFn: (paymentId: string) =>
      api<BbpsPayment>(`/merchant/bbps/payments/${paymentId}/inquire`, { method: "POST" }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["merchant-bbps-payments"] });
      void qc.invalidateQueries({ queryKey: ["my-balance"] });
      void qc.invalidateQueries({ queryKey: ["my-statement"] });
    },
  });
  const requestRefund = useMutation({
    mutationFn: (payment: BbpsPayment) =>
      api<RefundRequest>(`/merchant/bbps/payments/${payment.id}/refund-requests`, {
        method: "POST",
        body: { reason: refundReasons[payment.id] },
      }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["merchant-refunds"] });
      void qc.invalidateQueries({ queryKey: ["merchant-bbps-payments"] });
    },
  });
  const openDispute = useMutation({
    mutationFn: (payment: BbpsPayment) =>
      api<Dispute>("/merchant/disputes", {
        method: "POST",
        body: { payment_id: payment.id, reason: disputeReasons[payment.id] },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["merchant-disputes"] }),
  });

  const selectedBiller = billers.data?.find((item) => item.code === billerCode);
  const error = [
    categories.error,
    billers.error,
    payments.error,
    commissions.error,
    refunds.error,
    disputes.error,
    fetchBill.error,
    pay.error,
    inquire.error,
    requestRefund.error,
    openDispute.error,
  ].find(Boolean);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Bill payments</h1>
        <p className="text-sm text-muted-foreground">
          Select a mock biller, fetch a bill, then submit payment. An uncertain result stays reserved; inquire for its
          status instead of paying again.
        </p>
      </div>
      {error && <p role="alert" className="text-sm text-destructive">{error.message}</p>}

      {canPay && <Card>
        <CardHeader><CardTitle>Find and pay a bill</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label="Category">
              <Select
                disabled={!!idempotencyKey}
                value={category}
                onChange={(event) => {
                  setCategory(event.target.value);
                  setBillerCode("");
                  setBill(null);
                }}
              >
                <option value="">All categories</option>
                {categories.data?.map((item) => <option key={item}>{item}</option>)}
              </Select>
            </Field>
            <Field label="Biller">
              <Select
                required
                disabled={!!idempotencyKey}
                value={billerCode}
                onChange={(event) => {
                  setBillerCode(event.target.value);
                  setBill(null);
                }}
              >
                <option value="">Select a biller</option>
                {billers.data?.map((item) => <option key={item.code} value={item.code}>{item.name}</option>)}
              </Select>
            </Field>
            <Field label={selectedBiller?.customer_reference_label ?? "Customer reference"}>
              <Input
                autoComplete="off"
                minLength={4}
                maxLength={100}
                value={customerReference}
                disabled={!!idempotencyKey}
                onChange={(event) => {
                  setCustomerReference(event.target.value);
                  setBill(null);
                }}
              />
            </Field>
          </div>
          <Button
            disabled={!billerCode || customerReference.trim().length < 4 || fetchBill.isPending || !!idempotencyKey}
            onClick={() => fetchBill.mutate()}
          >
            {fetchBill.isPending ? "Fetching…" : "Fetch bill"}
          </Button>
          {bill && (
            <div className="rounded-lg border bg-muted/40 p-4">
              <div className="font-medium">{bill.biller_name} · {bill.summary}</div>
              <div className="mt-1 text-xl font-semibold">{formatPaise(bill.amount_paise)}</div>
              <div className="mt-1 text-xs text-muted-foreground">
                Expires {formatDate(bill.expires_at)}. A fresh bill fetch is required if it expires.
              </div>
              <Button
                className="mt-3"
                disabled={pay.isPending}
                onClick={() => {
                  const key = idempotencyKey || crypto.randomUUID();
                  setIdempotencyKey(key);
                  pay.mutate(key);
                }}
              >
                {pay.isPending ? "Submitting…" : idempotencyKey ? "Retry same request safely" : "Pay bill"}
              </Button>
            </div>
          )}
        </CardContent>
      </Card>}
      {!canPay && <p className="text-sm text-muted-foreground">Your role can view BBPS history but cannot make bill payments.</p>}

      <Card>
        <CardHeader><CardTitle>Payment history</CardTitle></CardHeader>
        <Table>
          <thead><tr><Th>Date</Th><Th>Biller</Th><Th>Amount</Th><Th>Commission</Th><Th>Status</Th><Th>Actions</Th></tr></thead>
          <tbody>
            {payments.data?.items.map((payment) => (
              <tr key={payment.id}>
                <Td className="whitespace-nowrap">{formatDate(payment.created_at)}</Td>
                <Td>{payment.biller_name}</Td>
                <Td>{formatPaise(payment.amount_paise)}</Td>
                <Td>{formatPaise(payment.commission_paise)}</Td>
                <Td><WorkflowBadge status={payment.status} /></Td>
                <Td>
                  <div className="min-w-52 space-y-2">
                    {(payment.status === "UNKNOWN" || payment.status === "PENDING") && (
                      <Button size="sm" variant="outline" disabled={inquire.isPending} onClick={() => inquire.mutate(payment.id)}>
                        Inquire status
                      </Button>
                    )}
                    {payment.status === "SUCCEEDED" && (canRefund || canDispute) && (
                      <>
                        {canRefund && <Input
                          aria-label={`Refund reason for ${payment.id}`}
                          placeholder="Refund reason"
                          value={refundReasons[payment.id] ?? ""}
                          onChange={(event) => setRefundReasons((current) => ({ ...current, [payment.id]: event.target.value }))}
                        />}
                        {canRefund && <Button
                          size="sm"
                          variant="outline"
                          disabled={(refundReasons[payment.id] ?? "").trim().length < 5 || requestRefund.isPending}
                          onClick={() => requestRefund.mutate(payment)}
                        >
                          Request full refund
                        </Button>}
                        {canDispute && <Input
                          aria-label={`Dispute reason for ${payment.id}`}
                          placeholder="Dispute reason"
                          value={disputeReasons[payment.id] ?? ""}
                          onChange={(event) => setDisputeReasons((current) => ({ ...current, [payment.id]: event.target.value }))}
                        />}
                        {canDispute && <Button
                          size="sm"
                          variant="outline"
                          disabled={(disputeReasons[payment.id] ?? "").trim().length < 5 || openDispute.isPending}
                          onClick={() => openDispute.mutate(payment)}
                        >
                          Open dispute
                        </Button>}
                      </>
                    )}
                  </div>
                </Td>
              </tr>
            ))}
            {payments.data?.items.length === 0 && <tr><Td colSpan={6} className="py-8 text-center text-muted-foreground">No bill payments yet.</Td></tr>}
          </tbody>
        </Table>
      </Card>

      <div className="grid gap-5 xl:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>Commission history</CardTitle></CardHeader>
          <Table>
            <thead><tr><Th>Date</Th><Th>Biller</Th><Th>Rate</Th><Th>Earned</Th></tr></thead>
            <tbody>
              {commissions.data?.items.map((item) => (
                <tr key={item.payment_id}>
                  <Td>{formatDate(item.created_at)}</Td><Td>{item.biller_name}</Td>
                  <Td>{(item.commission_bps / 100).toFixed(2)}%</Td><Td>{formatPaise(item.commission_paise)}</Td>
                </tr>
              ))}
              {commissions.data?.items.length === 0 && <tr><Td colSpan={4} className="py-6 text-center text-muted-foreground">No commission earned yet.</Td></tr>}
            </tbody>
          </Table>
        </Card>
        <Card>
          <CardHeader><CardTitle>Refunds and disputes</CardTitle></CardHeader>
          <CardContent className="space-y-4">
            <div>
              <h2 className="mb-2 text-sm font-medium">Refund requests</h2>
              <div className="space-y-2">
                {refunds.data?.items.map((item) => (
                  <div key={item.id} className="flex items-center justify-between gap-3 rounded border p-3 text-sm">
                    <span>{item.reason}</span><WorkflowBadge status={item.status} />
                  </div>
                ))}
                {refunds.data?.items.length === 0 && <p className="text-sm text-muted-foreground">No refund requests.</p>}
              </div>
            </div>
            <div>
              <h2 className="mb-2 text-sm font-medium">Disputes</h2>
              <div className="space-y-2">
                {disputes.data?.items.map((item) => (
                  <div key={item.id} className="flex items-center justify-between gap-3 rounded border p-3 text-sm">
                    <span>{item.reason}</span><WorkflowBadge status={item.status} />
                  </div>
                ))}
                {disputes.data?.items.length === 0 && <p className="text-sm text-muted-foreground">No disputes.</p>}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
