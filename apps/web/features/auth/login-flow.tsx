"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import Link from "next/link";
import { api } from "@/lib/api";
import type { LoginResult, Me, OtpIssued, PublicConfig } from "@/types/api";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/form";
import { Captcha } from "@/components/captcha";
import { cn } from "@/lib/utils";

type Step =
  | { name: "credentials" }
  | { name: "otp-code"; challenge: string; mobile: string; issued: OtpIssued };

type LoginMode = "merchant" | "admin";

export function LoginFlow({ mode }: { mode: LoginMode }) {
  const merchantOnly = mode === "merchant";
  const adminOnly = mode === "admin";
  const router = useRouter();
  const qc = useQueryClient();
  const { data: config } = useQuery({ queryKey: ["auth-config"], queryFn: () => api<PublicConfig>("/auth/config") });

  const [method, setMethod] = useState<"password" | "otp">(merchantOnly ? "otp" : "password");
  const [step, setStep] = useState<Step>({ name: "credentials" });
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mobile, setMobile] = useState("");
  const [code, setCode] = useState("");
  const [captcha, setCaptcha] = useState<string | null>(null);
  const [captchaKey, setCaptchaKey] = useState(0);
  const [busy, setBusy] = useState(false);
  const [signOutFailed, setSignOutFailed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [wait, setWait] = useState(0);

  const needsCaptcha = !!config && config.captcha.provider !== "none";
  const captchaOk = !needsCaptcha || !!captcha;

  useEffect(() => {
    if (wait <= 0) return;
    const t = setTimeout(() => setWait((w) => w - 1), 1000);
    return () => clearTimeout(t);
  }, [wait]);

  async function finish(me: Me) {
    if ((merchantOnly && me.user_type !== "MERCHANT") || (adminOnly && me.user_type !== "ADMIN")) {
      try {
        await api<void>("/auth/logout", { method: "POST" });
      } catch {
        qc.clear();
        setStep({ name: "credentials" });
        setSignOutFailed(true);
        setError("This account cannot sign in here, and sign-out could not be confirmed.");
        return;
      }
      qc.clear();
      setStep({ name: "credentials" });
      setSignOutFailed(false);
      setError(merchantOnly ? "Use a merchant account to sign in here." : "Use an admin account to sign in here.");
      return;
    }
    qc.setQueryData(["me"], me);
    router.replace(me.user_type === "ADMIN" ? "/admin" : "/merchant");
  }

  function resetCaptcha() {
    setCaptcha(null);
    setCaptchaKey((k) => k + 1);
  }

  async function run<T>(fn: () => Promise<T>, onDone: (v: T) => void | Promise<void>, resetOnError = false) {
    setBusy(true);
    setError(null);
    try {
      await onDone(await fn());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
      if (resetOnError) resetCaptcha();
    } finally {
      setBusy(false);
    }
  }

  function retrySignOut() {
    void run(
      () => api<void>("/auth/logout", { method: "POST" }),
      () => {
        qc.clear();
        setSignOutFailed(false);
        setError("Signed out. This account does not have Super Admin access.");
      },
    );
  }

  async function handleResult(r: LoginResult) {
    setCode("");
    await finish(r.user);
  }

  const submitPassword = (e: React.FormEvent) => {
    e.preventDefault();
    void run(
      () => api<LoginResult>("/auth/login", { method: "POST", body: { email, password, captcha_token: captcha } }),
      handleResult,
      true,
    );
  };

  const requestOtp = (e?: React.FormEvent) => {
    e?.preventDefault();
    void run(
      () => api<OtpIssued>("/auth/otp/request", { method: "POST", body: { mobile, captcha_token: captcha } }),
      (issued) => {
        setWait(issued.resend_after);
        setCode("");
        setStep({ name: "otp-code", challenge: issued.challenge_id, mobile, issued });
      },
      true,
    );
  };

  const submitCode = (e: React.FormEvent) => {
    e.preventDefault();
    if (step.name === "otp-code")
      void run(() => api<LoginResult>("/auth/otp/verify", { method: "POST", body: { challenge_id: step.challenge, code } }), handleResult);
  };

  function back() {
    setStep({ name: "credentials" });
    setCode("");
    setError(null);
    setPassword("");
    resetCaptcha();
  }

  const title = step.name === "otp-code" ? "Enter your code" : merchantOnly ? "Merchant sign in with mobile OTP" : "Admin sign in";

  return (
    <div className="grid min-h-screen place-items-center bg-sidebar px-4 py-8">
      <div className="w-full max-w-md rounded-lg bg-card p-7 shadow-xl">
        <div className="mb-6 flex items-center gap-2">
          <ShieldCheck className="h-7 w-7 text-primary" aria-hidden />
          <div>
            <h1 className="text-lg font-semibold leading-tight">{merchantOnly ? "Merchant Portal" : "BBPS Admin"}</h1>
            <p className="text-xs text-muted-foreground">{title}</p>
          </div>
        </div>

        {step.name === "credentials" && !merchantOnly && !adminOnly && config?.otp_login_enabled && (
          <div role="tablist" className="mb-5 grid grid-cols-2 rounded-md bg-muted p-1 text-sm font-medium">
            {(["password", "otp"] as const).map((m) => (
              <button
                key={m}
                role="tab"
                aria-selected={method === m}
                onClick={() => {
                  setMethod(m);
                  setError(null);
                  resetCaptcha();
                }}
                className={cn("rounded px-3 py-2", method === m ? "bg-card shadow-sm" : "text-muted-foreground")}
              >
                {m === "password" ? "Email and password" : "Mobile OTP"}
              </button>
            ))}
          </div>
        )}

        {step.name === "credentials" && method === "password" && !merchantOnly && (
          <form onSubmit={submitPassword} className="space-y-4">
            <Field label="Email">
              <Input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </Field>
            <Field label="Password">
              <Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
            </Field>
            {config && <Captcha key={captchaKey} config={config.captcha} onToken={setCaptcha} />}
            <Err message={error} />
            <Button type="submit" className="w-full" disabled={busy || !captchaOk}>
              {busy ? "Signing in…" : "Sign in"}
            </Button>
          </form>
        )}

        {step.name === "credentials" && method === "otp" && !adminOnly && (
          <form onSubmit={requestOtp} className="space-y-4">
            {config && !config.otp_login_enabled && (
              <p role="alert" className="text-sm text-destructive">Mobile OTP sign-in is currently unavailable.</p>
            )}
            <Field label="Mobile number" hint="For merchant accounts. We will send a one-time code by SMS.">
              <Input
                inputMode="numeric"
                maxLength={10}
                autoComplete="tel-national"
                placeholder="10-digit mobile number"
                required
                value={mobile}
                onChange={(e) => setMobile(e.target.value.replace(/\D/g, ""))}
              />
            </Field>
            {config && <Captcha key={captchaKey} config={config.captcha} onToken={setCaptcha} />}
            <Err message={error} />
            <Button
              type="submit"
              className="w-full"
              disabled={busy || !config?.otp_login_enabled || !captchaOk || mobile.length !== 10}
            >
              {busy ? "Sending…" : "Send code"}
            </Button>
          </form>
        )}

        {signOutFailed && (
          <Button type="button" variant="outline" className="mt-4 w-full" disabled={busy} onClick={retrySignOut}>
            Retry sign out
          </Button>
        )}

        {step.name === "otp-code" && (
          <form onSubmit={submitCode} className="space-y-4">
            <p className="text-sm text-muted-foreground">We sent a 6-digit code to ******{step.mobile.slice(-4)}. It expires in {Math.round(step.issued.expires_in / 60)} minutes.</p>
            {step.issued.dev_otp && (
              <p className="rounded-md border border-warning/40 bg-warning/10 px-3 py-2 text-sm">
                Development mode: your code is <b className="font-mono">{step.issued.dev_otp}</b>
              </p>
            )}
            <Field label="6-digit code">
              <Input
                autoFocus
                required
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
                className="text-center font-mono text-lg tracking-[0.35em]"
              />
            </Field>
            <Err message={error} />
            <Button type="submit" className="w-full" disabled={busy || code.length < 4}>
              {busy ? "Verifying…" : "Verify"}
            </Button>
            <div className="flex items-center justify-between text-sm">
              <button type="button" className="text-muted-foreground underline" onClick={back}>Back</button>
              <button type="button" className="text-primary underline disabled:text-muted-foreground disabled:no-underline" disabled={wait > 0 || busy} onClick={() => requestOtp()}>
                {wait > 0 ? `Resend in ${wait}s` : "Resend code"}
              </button>
            </div>
          </form>
        )}

        {adminOnly && (
          <p className="mt-5 text-xs text-muted-foreground">
            <Link href="/" className="text-primary hover:underline">Back to homepage</Link>
          </p>
        )}
        {merchantOnly && (
          <p className="mt-5 text-xs text-muted-foreground">
            Administrator? <Link href="/cms/login" className="text-primary hover:underline">Admin sign in</Link>
          </p>
        )}
      </div>
    </div>
  );
}

function Err({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
      {message}
    </p>
  );
}
