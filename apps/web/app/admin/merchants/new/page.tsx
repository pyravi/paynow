"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { can, useMe } from "@/hooks/use-auth";
import { merchantCreateSchema, type MerchantCreateValues } from "@/lib/schemas";
import { clean } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/form";
import { ProfileFields, blankProfile } from "@/features/merchants/profile-fields";
import type { Merchant } from "@/types/api";

export default function NewMerchantPage() {
  const { data: me } = useMe();
  const router = useRouter();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<MerchantCreateValues>({
    resolver: zodResolver(merchantCreateSchema),
    defaultValues: { legal_name: "", trade_name: "", email: "", mobile: "", profile: blankProfile(), owner: { full_name: "", email: "", password: "" } },
  });

  if (me && !can(me, "merchants:create")) {
    return <p className="text-sm text-muted-foreground">Your role cannot register merchants.</p>;
  }

  async function onSubmit(v: MerchantCreateValues) {
    setError(null);
    try {
      const body = { ...clean(v), profile: clean(v.profile) };
      const merchant = await api<Merchant>("/admin/merchants", { method: "POST", body });
      qc.invalidateQueries({ queryKey: ["merchants"] });
      qc.invalidateQueries({ queryKey: ["merchant-stats"] });
      router.push(`/admin/merchants/${merchant.id}`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not register merchant");
    }
  }

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="mx-auto max-w-3xl space-y-5" noValidate>
      <div>
        <h1 className="text-2xl font-semibold">Register merchant</h1>
        <p className="text-sm text-muted-foreground">New merchants start as Pending. A checker must activate them.</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Business details</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <Field label="Legal name *" error={errors.legal_name?.message}>
            <Input {...register("legal_name")} />
          </Field>
          <Field label="Trade name" error={errors.trade_name?.message}>
            <Input {...register("trade_name")} />
          </Field>
          <Field label="Business email *" error={errors.email?.message}>
            <Input type="email" {...register("email")} />
          </Field>
          <Field label="Business mobile *" error={errors.mobile?.message}>
            <Input inputMode="numeric" maxLength={10} {...register("mobile")} />
          </Field>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Address and contact</CardTitle>
        </CardHeader>
        <CardContent>
          <ProfileFields register={register} errors={errors.profile} prefix="profile." />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Owner login</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <Field label="Owner name *" error={errors.owner?.full_name?.message}>
            <Input autoComplete="off" {...register("owner.full_name")} />
          </Field>
          <Field label="Owner email *" error={errors.owner?.email?.message}>
            <Input type="email" autoComplete="off" {...register("owner.email")} />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Initial password *" error={errors.owner?.password?.message} hint="Interim until OTP sign-in ships. Share it securely and never by chat or email.">
              <Input type="password" autoComplete="new-password" {...register("owner.password")} />
            </Field>
          </div>
        </CardContent>
      </Card>

      {error && (
        <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
          {error}
        </p>
      )}
      <div className="flex gap-3">
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? "Registering…" : "Register merchant"}
        </Button>
        <Button type="button" variant="outline" onClick={() => router.back()}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
