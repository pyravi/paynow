"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Field, Textarea } from "@/components/ui/form";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { Merchant, MerchantStatus } from "@/types/api";

const NEXT: Record<MerchantStatus, { to: MerchantStatus; label: string; danger?: boolean; reason?: boolean }[]> = {
  PENDING: [
    { to: "ACTIVE", label: "Activate" },
    { to: "CLOSED", label: "Close", danger: true, reason: true },
  ],
  ACTIVE: [
    { to: "SUSPENDED", label: "Suspend", danger: true, reason: true },
    { to: "CLOSED", label: "Close", danger: true, reason: true },
  ],
  SUSPENDED: [
    { to: "ACTIVE", label: "Reactivate" },
    { to: "CLOSED", label: "Close", danger: true, reason: true },
  ],
  CLOSED: [],
};

export function StatusPanel({ merchant }: { merchant: Merchant }) {
  const qc = useQueryClient();
  const [pending, setPending] = useState<(typeof NEXT)[MerchantStatus][number] | null>(null);
  const [reason, setReason] = useState("");
  const options = NEXT[merchant.status];

  const mutation = useMutation({
    mutationFn: (to: MerchantStatus) =>
      api<Merchant>(`/admin/merchants/${merchant.id}/status`, { method: "POST", body: { status: to, reason: reason || null } }),
    onSuccess: () => {
      setPending(null);
      setReason("");
      qc.invalidateQueries({ queryKey: ["merchant", merchant.id] });
      qc.invalidateQueries({ queryKey: ["audit"] });
      qc.invalidateQueries({ queryKey: ["merchants"] });
      qc.invalidateQueries({ queryKey: ["merchant-stats"] });
    },
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Account status</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {merchant.status_reason && <p className="text-sm text-muted-foreground">Reason on record: {merchant.status_reason}</p>}
        {options.length === 0 && <p className="text-sm text-muted-foreground">This account is closed and cannot be changed.</p>}
        {!pending && (
          <div className="flex flex-wrap gap-2">
            {options.map((o) => (
              <Button key={o.to} variant={o.danger ? "destructive" : "default"} onClick={() => setPending(o)}>
                {o.label}
              </Button>
            ))}
          </div>
        )}
        {pending && (
          <div className="space-y-3">
            {pending.reason && (
              <Field label="Reason (required)">
                <Textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} />
              </Field>
            )}
            {!pending.reason && <p className="text-sm">Confirm: {pending.label.toLowerCase()} this merchant?</p>}
            {mutation.error && (
              <p role="alert" className="text-sm text-destructive">
                {mutation.error.message}
              </p>
            )}
            <div className="flex gap-2">
              <Button
                variant={pending.danger ? "destructive" : "default"}
                disabled={mutation.isPending || (!!pending.reason && !reason.trim())}
                onClick={() => mutation.mutate(pending.to)}
              >
                Confirm {pending.label.toLowerCase()}
              </Button>
              <Button variant="outline" onClick={() => setPending(null)}>
                Cancel
              </Button>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
