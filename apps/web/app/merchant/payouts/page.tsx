"use client";

import Link from "next/link";
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { WorkflowBadge } from "@/components/ui/badge";
import { Table, Td, Th } from "@/components/ui/table";
import { can, useMe } from "@/hooks/use-auth";
import { api } from "@/lib/api";
import { formatDate, formatPaise } from "@/lib/utils";
import type { KycCase, Page, PayoutRequest } from "@/types/api";

export default function MerchantPayoutsPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [amount, setAmount] = useState("");
  const [beneficiaryName, setBeneficiaryName] = useState("");
  const [accountNumber, setAccountNumber] = useState("");
  const [ifsc, setIfsc] = useState("");
  const [requestKey, setRequestKey] = useState("");
  const canRequest = can(me, "payouts:request_own");
  const kyc = useQuery({
    queryKey: ["my-kyc"],
    queryFn: () => api<KycCase | null>("/merchant/kyc"),
  });
  const requests = useQuery({
    queryKey: ["my-payout-requests"],
    queryFn: () => api<Page<PayoutRequest>>("/merchant/payouts?page_size=100"),
  });
  const create = useMutation({
    mutationFn: (idempotencyKey: string) =>
      api<PayoutRequest>("/merchant/payouts", {
        method: "POST",
        body: {
          amount_rupees: amount,
          beneficiary_name: beneficiaryName,
          account_number: accountNumber,
          ifsc,
          idempotency_key: idempotencyKey,
        },
      }),
    onSuccess: () => {
      setAmount("");
      setBeneficiaryName("");
      setAccountNumber("");
      setIfsc("");
      setRequestKey("");
      void qc.invalidateQueries({ queryKey: ["my-payout-requests"] });
      void qc.invalidateQueries({ queryKey: ["my-balance"] });
    },
  });
  const kycApproved = kyc.data?.status === "APPROVED";

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">Request a payout</h1>
        <p className="text-sm text-muted-foreground">
          Request a transfer from your wallet to a bank account. Funds are reserved while a request is pending.
        </p>
      </div>
      <Card>
        <CardContent className="space-y-2 text-sm">
          <p>Approved requests are paid manually by an administrator outside this portal.</p>
          <p>The wallet is debited only after a checker records the completed transfer and its bank UTR.</p>
          <p>Bank account details are encrypted at rest and shown to authorized payout staff only when needed.</p>
        </CardContent>
      </Card>

      {kyc.error && <p role="alert" className="text-sm text-destructive">{kyc.error.message}</p>}
      {kyc.data && !kycApproved && (
        <p className="text-sm text-muted-foreground">
          Approved KYC is required before requesting a payout.{" "}
          <Link className="text-primary underline" href="/merchant/kyc">Complete KYC</Link>
        </p>
      )}
      {canRequest && kycApproved && (
        <Card>
          <CardHeader><CardTitle>Bank transfer details</CardTitle></CardHeader>
          <CardContent>
            <form
              className="grid gap-4 sm:grid-cols-2"
              onSubmit={(event) => {
                event.preventDefault();
                const key = requestKey || crypto.randomUUID();
                setRequestKey(key);
                create.mutate(key);
              }}
            >
              <Field label="Amount (INR)">
                <Input
                  inputMode="decimal"
                  pattern="^[0-9]+([.][0-9]{1,2})?$"
                  placeholder="1000.00"
                  required
                  value={amount}
                  onChange={(event) => setAmount(event.target.value)}
                />
              </Field>
              <Field label="Beneficiary name">
                <Input
                  autoComplete="name"
                  maxLength={200}
                  minLength={2}
                  required
                  value={beneficiaryName}
                  onChange={(event) => setBeneficiaryName(event.target.value)}
                />
              </Field>
              <Field label="Bank account number" hint="9–18 digits">
                <Input
                  autoComplete="off"
                  inputMode="numeric"
                  maxLength={18}
                  minLength={9}
                  pattern="[0-9]{9,18}"
                  required
                  value={accountNumber}
                  onChange={(event) => setAccountNumber(event.target.value.replace(/\D/g, ""))}
                />
              </Field>
              <Field label="IFSC">
                <Input
                  autoComplete="off"
                  maxLength={11}
                  minLength={11}
                  pattern="[A-Za-z]{4}0[A-Za-z0-9]{6}"
                  required
                  value={ifsc}
                  onChange={(event) => setIfsc(event.target.value.toUpperCase())}
                />
              </Field>
              <div className="sm:col-span-2">
                {create.error && <p role="alert" className="mb-3 text-sm text-destructive">{create.error.message}</p>}
                <Button type="submit" disabled={create.isPending}>
                  {create.isPending ? "Submitting…" : "Submit payout request"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}
      {!canRequest && <p className="text-sm text-muted-foreground">Your role can view payout requests but cannot create them.</p>}

      {requests.error && <p role="alert" className="text-sm text-destructive">{requests.error.message}</p>}
      <Card>
        <CardHeader><CardTitle>Payout history</CardTitle></CardHeader>
        <Table>
          <thead>
            <tr><Th>Requested</Th><Th>Amount</Th><Th>Beneficiary</Th><Th>Bank</Th><Th>Status</Th><Th>Bank UTR</Th><Th>Review note</Th></tr>
          </thead>
          <tbody>
            {requests.data?.items.map((item) => (
              <tr key={item.id}>
                <Td className="whitespace-nowrap">{formatDate(item.created_at)}</Td>
                <Td>{formatPaise(item.amount_paise)}</Td>
                <Td>{item.beneficiary_name} · ••••{item.account_last4}</Td>
                <Td className="font-mono">{item.ifsc}</Td>
                <Td><WorkflowBadge status={item.status} /></Td>
                <Td className="font-mono">{item.bank_utr ?? "—"}</Td>
                <Td>{item.review_reason ?? "—"}</Td>
              </tr>
            ))}
            {requests.data && requests.data.items.length === 0 && (
              <tr><Td colSpan={7} className="py-8 text-center text-muted-foreground">No payout requests yet.</Td></tr>
            )}
            {requests.isLoading && <tr><Td colSpan={7} className="py-8 text-center text-muted-foreground">Loading…</Td></tr>}
          </tbody>
        </Table>
      </Card>
    </div>
  );
}
