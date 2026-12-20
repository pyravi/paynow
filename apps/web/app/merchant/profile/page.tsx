"use client";

import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { can, useMe } from "@/hooks/use-auth";
import { profileSchema, type ProfileValues } from "@/lib/schemas";
import { clean } from "@/lib/utils";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusBadge } from "@/components/ui/badge";
import { ProfileFields, blankProfile } from "@/features/merchants/profile-fields";
import type { Merchant } from "@/types/api";

export default function MerchantProfilePage() {
  const { data: me } = useMe();
  const qc = useQueryClient();
  const [saved, setSaved] = useState(false);
  const { data: m, error } = useQuery({ queryKey: ["my-merchant"], queryFn: () => api<Merchant>("/merchant/profile") });
  const editable = can(me, "profile:update_own") && m?.status !== "CLOSED";

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isDirty },
  } = useForm<ProfileValues>({ resolver: zodResolver(profileSchema), defaultValues: blankProfile() });

  useEffect(() => {
    if (m) reset(blankProfile(m.profile));
  }, [m, reset]);

  const save = useMutation({
    mutationFn: (v: ProfileValues) => api<Merchant>("/merchant/profile", { method: "PATCH", body: clean(v) }),
    onSuccess: (updated) => {
      qc.setQueryData(["my-merchant"], updated);
      setSaved(true);
    },
  });

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <h1 className="text-2xl font-semibold">KYC and profile</h1>
        <p className="text-sm text-muted-foreground">Manage your business profile and submit identity documents for review.</p>
      </div>
      {error && <p className="text-sm text-destructive">{error.message}</p>}
      {m && (
        <>
          <Card>
            <CardHeader>
              <CardTitle>Business</CardTitle>
            </CardHeader>
            <CardContent className="grid gap-3 text-sm sm:grid-cols-2">
              <div><span className="text-muted-foreground">Legal name</span><div>{m.legal_name}</div></div>
              <div><span className="text-muted-foreground">Merchant code</span><div className="font-mono">{m.code}</div></div>
              <div><span className="text-muted-foreground">Email</span><div>{m.email}</div></div>
              <div><span className="text-muted-foreground">Mobile</span><div>{m.mobile}</div></div>
              <div><span className="text-muted-foreground">Status</span><div className="mt-0.5"><StatusBadge status={m.status} /></div></div>
              <p className="text-xs text-muted-foreground sm:col-span-2">To change legal details, contact support.</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Identity verification</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="text-sm text-muted-foreground">Submit your PAN and business evidence, then track the review status.</p>
              <Link href="/merchant/kyc" className="mt-3 inline-block text-sm font-medium text-primary">
                Open KYC submission
              </Link>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Contact and address</CardTitle>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={handleSubmit((v) => {
                  setSaved(false);
                  save.mutate(v);
                })}
                className="space-y-4"
                noValidate
              >
                <ProfileFields register={register} errors={errors} prefix="" disabled={!editable} />
                {save.error && <p role="alert" className="text-sm text-destructive">{save.error.message}</p>}
                {saved && <p role="status" className="text-sm text-success">Profile saved.</p>}
                {editable && (
                  <Button type="submit" disabled={save.isPending || !isDirty}>
                    {save.isPending ? "Saving…" : "Save changes"}
                  </Button>
                )}
                {!editable && <p className="text-sm text-muted-foreground">Your role has read-only access to the profile.</p>}
              </form>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
