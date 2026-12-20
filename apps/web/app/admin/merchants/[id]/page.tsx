"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft } from "lucide-react";
import { api, qs } from "@/lib/api";
import { can, useMe } from "@/hooks/use-auth";
import { merchantEditSchema, type MerchantEditValues } from "@/lib/schemas";
import { clean, formatDate } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { Field, Input } from "@/components/ui/form";
import { ProfileFields, blankProfile } from "@/features/merchants/profile-fields";
import { StatusPanel } from "@/features/merchants/status-panel";
import { AuditTable } from "@/features/merchants/audit-table";
import { MerchantKycPanel } from "@/features/kyc/merchant-kyc-panel";
import type { AuditLog, Merchant, Page } from "@/types/api";

function EditForm({ merchant, onDone }: { merchant: Merchant; onDone: () => void }) {
  const qc = useQueryClient();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<MerchantEditValues>({
    resolver: zodResolver(merchantEditSchema),
    defaultValues: {
      legal_name: merchant.legal_name,
      trade_name: merchant.trade_name ?? "",
      email: merchant.email,
      mobile: merchant.mobile,
      profile: blankProfile(merchant.profile),
    },
  });
  const save = useMutation({
    mutationFn: (v: MerchantEditValues) =>
      api<Merchant>(`/admin/merchants/${merchant.id}`, {
        method: "PATCH",
        body: { ...v, trade_name: v.trade_name || null, profile: v.profile },
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["merchant", merchant.id] });
      qc.invalidateQueries({ queryKey: ["audit"] });
      qc.invalidateQueries({ queryKey: ["merchants"] });
      onDone();
    },
  });
  return (
    <form onSubmit={handleSubmit((v) => save.mutate({ ...v, profile: clean(v.profile) as MerchantEditValues["profile"] }))} className="space-y-4" noValidate>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Legal name" error={errors.legal_name?.message}>
          <Input {...register("legal_name")} />
        </Field>
        <Field label="Trade name" error={errors.trade_name?.message}>
          <Input {...register("trade_name")} />
        </Field>
        <Field label="Business email" error={errors.email?.message}>
          <Input type="email" {...register("email")} />
        </Field>
        <Field label="Business mobile" error={errors.mobile?.message}>
          <Input inputMode="numeric" maxLength={10} {...register("mobile")} />
        </Field>
      </div>
      <ProfileFields register={register} errors={errors.profile} prefix="profile." />
      {save.error && (
        <p role="alert" className="text-sm text-destructive">
          {save.error.message}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? "Saving…" : "Save changes"}
        </Button>
        <Button type="button" variant="outline" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function Row({ label, value }: { label: string; value?: string | null }) {
  return (
    <div>
      <dt className="text-xs uppercase tracking-wide text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 text-sm">{value || "-"}</dd>
    </div>
  );
}

export default function MerchantDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { data: me } = useMe();
  const [editing, setEditing] = useState(false);

  const merchant = useQuery({ queryKey: ["merchant", id], queryFn: () => api<Merchant>(`/merchants/${id}`) });
  const audit = useQuery({
    queryKey: ["audit", { merchant: id }],
    queryFn: () => api<Page<AuditLog>>(`/admin/audit-logs${qs({ merchant_id: id, page_size: 20 })}`),
    enabled: can(me, "audit:read"),
  });

  if (merchant.isLoading) return <p className="text-sm text-muted-foreground">Loading…</p>;
  if (merchant.error || !merchant.data) return <p className="text-sm text-destructive">{merchant.error?.message ?? "Not found"}</p>;
  const m = merchant.data;

  return (
    <div className="space-y-5">
      <Link href="/admin/merchants" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Merchants
      </Link>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold">{m.trade_name ?? m.legal_name}</h1>
        <StatusBadge status={m.status} />
        <span className="font-mono text-sm text-muted-foreground">{m.code}</span>
      </div>

      <div className="grid gap-5 lg:grid-cols-[1fr_20rem]">
        <Card>
          <CardHeader className="flex items-center justify-between">
            <CardTitle>Details</CardTitle>
            {can(me, "merchants:update") && !editing && m.status !== "CLOSED" && (
              <Button variant="outline" size="sm" onClick={() => setEditing(true)}>
                Edit
              </Button>
            )}
          </CardHeader>
          <CardContent>
            {editing ? (
              <EditForm merchant={m} onDone={() => setEditing(false)} />
            ) : (
              <dl className="grid gap-4 sm:grid-cols-2">
                <Row label="Legal name" value={m.legal_name} />
                <Row label="Trade name" value={m.trade_name} />
                <Row label="Email" value={m.email} />
                <Row label="Mobile" value={m.mobile} />
                <Row label="Contact person" value={m.profile?.contact_person} />
                <Row label="Address" value={m.profile?.address_line1} />
                <Row label="City" value={m.profile?.city} />
                <Row label="State" value={m.profile?.state} />
                <Row label="Pincode" value={m.profile?.pincode} />
                <Row label="Registered" value={formatDate(m.created_at)} />
              </dl>
            )}
          </CardContent>
        </Card>
        {can(me, "merchants:status") && <StatusPanel merchant={m} />}
      </div>

      {can(me, "kyc:review") && (
        <MerchantKycPanel
          merchantId={m.id}
          canSubmitForMerchant={can(me, "kyc:submit_for_merchant")}
        />
      )}

      {can(me, "audit:read") && (
        <Card>
          <CardHeader>
            <CardTitle>Audit trail</CardTitle>
          </CardHeader>
          <AuditTable items={audit.data?.items ?? []} showEntity={false} />
        </Card>
      )}
    </div>
  );
}
