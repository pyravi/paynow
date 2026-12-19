"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { loginSchema, type LoginValues } from "@/lib/schemas";
import type { Me } from "@/types/api";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form";

export function LoginForm({ superAdminOnly = false }: { superAdminOnly?: boolean }) {
  const router = useRouter();
  const qc = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({ resolver: zodResolver(loginSchema) });

  async function onSubmit(values: LoginValues) {
    setError(null);
    try {
      const me = await api<Me>("/auth/login", { method: "POST", body: values });
      if (superAdminOnly && (me.user_type !== "ADMIN" || !me.roles.includes("SUPER_ADMIN"))) {
        await api<void>("/auth/logout", { method: "POST" });
        qc.clear();
        setError("This account does not have Super Admin access.");
        return;
      }

      qc.setQueryData(["me"], me);
      router.replace(me.user_type === "ADMIN" ? "/admin" : "/merchant");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Sign in failed");
    }
  }

  return (
    <div className="grid min-h-screen place-items-center bg-sidebar px-4">
      <div className="w-full max-w-sm rounded-lg bg-card p-7 shadow-xl">
        <div className="mb-6 flex items-center gap-2">
          <ShieldCheck className="h-7 w-7 text-primary" aria-hidden />
          <div>
            <h1 className="text-lg font-semibold leading-tight">{superAdminOnly ? "BBPS CMS" : "BBPS Platform"}</h1>
            <p className="text-xs text-muted-foreground">
              {superAdminOnly ? "Super Admin sign in" : "Sign in to continue"}
            </p>
          </div>
        </div>
        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          <Field label="Email" error={errors.email?.message}>
            <Input type="email" autoComplete="username" {...register("email")} />
          </Field>
          <Field label="Password" error={errors.password?.message}>
            <Input type="password" autoComplete="current-password" {...register("password")} />
          </Field>
          {error && (
            <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
              {error}
            </p>
          )}
          <Button type="submit" className="w-full" disabled={isSubmitting}>
            {isSubmitting ? "Signing in…" : superAdminOnly ? "Sign in to CMS" : "Sign in"}
          </Button>
        </form>
        {superAdminOnly ? (
          <p className="mt-5 text-xs text-muted-foreground">
            <Link href="/" className="text-primary hover:underline">
              Back to homepage
            </Link>
          </p>
        ) : (
          <p className="mt-5 text-xs text-muted-foreground">
            Mobile OTP sign-in and admin MFA are planned for Sprint 2.
          </p>
        )}
      </div>
    </div>
  );
}
