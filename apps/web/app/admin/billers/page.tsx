"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/form";
import { Table, Td, Th } from "@/components/ui/table";
import { can, useMe } from "@/hooks/use-auth";
import { api } from "@/lib/api";
import type { CommissionRate, ManagedBiller } from "@/types/api";

export default function BillerManagementPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [rates, setRates] = useState<Record<string, string>>({});
  const billers = useQuery({
    queryKey: ["managed-billers"],
    queryFn: () => api<ManagedBiller[]>("/admin/bbps/billers"),
    enabled: can(me, "bbps:read"),
  });
  const commissionRates = useQuery({
    queryKey: ["commission-rates"],
    queryFn: () => api<{ items: CommissionRate[] }>("/admin/commissions/rates"),
    enabled: can(me, "bbps:read"),
  });
  const setAvailability = useMutation({
    mutationFn: (input: { code: string; enabled: boolean }) =>
      api<ManagedBiller>(`/admin/bbps/billers/${input.code}`, {
        method: "PATCH",
        body: { enabled: input.enabled },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["managed-billers"] }),
  });
  const updateRate = useMutation({
    mutationFn: (code: string) =>
      api<CommissionRate>(`/admin/commissions/rates/${code}`, {
        method: "PUT",
        body: { rate_bps: Number(rates[code]) },
      }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["commission-rates"] }),
  });

  const rateByCode = new Map(commissionRates.data?.items.map((rate) => [rate.biller_code, rate]) ?? []);
  const errors = [billers.error, commissionRates.error, setAvailability.error, updateRate.error].filter(Boolean);
  if (!can(me, "bbps:read")) {
    return <p className="text-sm text-muted-foreground">Your role cannot view biller management.</p>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Biller management</h1>
        <p className="text-sm text-muted-foreground">
          Manage availability for billers supported by the configured provider and commission rates for new payments.
        </p>
      </div>
      {errors[0] && <p role="alert" className="text-sm text-destructive">{errors[0].message}</p>}
      <Card>
        <CardHeader><CardTitle>Supported billers</CardTitle></CardHeader>
        <CardContent>
          <Table>
            <thead>
              <tr><Th>Biller</Th><Th>Category</Th><Th>Customer reference</Th><Th>Commission</Th><Th>Availability</Th></tr>
            </thead>
            <tbody>
              {billers.data?.map((biller) => {
                const rate = rateByCode.get(biller.code);
                return (
                  <tr key={biller.code}>
                    <Td>{biller.name}<div className="text-xs text-muted-foreground">{biller.code}</div></Td>
                    <Td>{biller.category}</Td>
                    <Td>{biller.customer_reference_label}</Td>
                    <Td>
                      <div className="flex items-center gap-2">
                        <Input
                          aria-label={`Commission basis points for ${biller.name}`}
                          type="number"
                          min={0}
                          max={10000}
                          step={1}
                          className="max-w-28"
                          value={rates[biller.code] ?? String(rate?.rate_bps ?? 0)}
                          onChange={(event) => setRates((current) => ({ ...current, [biller.code]: event.target.value }))}
                        />
                        {can(me, "commissions:manage") && (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={updateRate.isPending || rates[biller.code] === undefined}
                            onClick={() => updateRate.mutate(biller.code)}
                          >
                            Save
                          </Button>
                        )}
                      </div>
                    </Td>
                    <Td>
                      {can(me, "bbps:biller_manage") ? (
                        <Button
                          size="sm"
                          variant={biller.enabled ? "outline" : "default"}
                          disabled={setAvailability.isPending}
                          onClick={() => setAvailability.mutate({ code: biller.code, enabled: !biller.enabled })}
                        >
                          {biller.enabled ? "Disable" : "Enable"}
                        </Button>
                      ) : (
                        biller.enabled ? "Enabled" : "Disabled"
                      )}
                    </Td>
                  </tr>
                );
              })}
              {billers.data?.length === 0 && (
                <tr><Td colSpan={5} className="py-8 text-center text-muted-foreground">No supported billers found.</Td></tr>
              )}
            </tbody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
