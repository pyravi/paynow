"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { can, useMe } from "@/hooks/use-auth";
import { api } from "@/lib/api";
import type { ProviderConfig } from "@/types/api";

export default function ProviderConfigurationPage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const config = useQuery({
    queryKey: ["provider-config"],
    queryFn: () => api<ProviderConfig>("/admin/providers/config"),
    enabled: can(me, "providers:read"),
  });
  const update = useMutation({
    mutationFn: (mode: ProviderConfig["mode"]) =>
      api<ProviderConfig>("/admin/providers/config", { method: "PUT", body: { mode } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["provider-config"] }),
  });

  if (!can(me, "providers:read")) {
    return <p className="text-sm text-muted-foreground">Your role cannot view provider configuration.</p>;
  }

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Provider configuration</h1>
        <p className="text-sm text-muted-foreground">
          Only mock and disabled modes are available. Partner credentials are never stored or shown here.
        </p>
      </div>
      {config.error && <p role="alert" className="text-sm text-destructive">{config.error.message}</p>}
      {update.error && <p role="alert" className="text-sm text-destructive">{update.error.message}</p>}
      <Card>
        <CardHeader><CardTitle>BBPS provider mode</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="rounded-md border p-4">
            <p className="font-medium">Current mode: {config.data?.mode ?? "Loading…"}</p>
            <p className="text-sm text-muted-foreground">
              Source: {config.data?.source ?? "—"}
              {config.data?.updated_at ? ` · Updated ${new Date(config.data.updated_at).toLocaleString()}` : ""}
            </p>
          </div>
          {can(me, "providers:manage") && (
            <div className="flex flex-wrap gap-3">
              <Button
                variant="outline"
                disabled={update.isPending || config.data?.mode === "mock"}
                onClick={() => update.mutate("mock")}
              >
                Enable development mock
              </Button>
              <Button
                variant="destructive"
                disabled={update.isPending || config.data?.mode === "disabled"}
                onClick={() => update.mutate("disabled")}
              >
                Disable BBPS
              </Button>
            </div>
          )}
          {update.data && <p role="status" className="text-sm">Provider mode updated to {update.data.mode}.</p>}
          <p className="text-xs text-muted-foreground">
            Disabling is blocked while payments or refunds have unresolved outcomes. The mock provider cannot be enabled in production.
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
