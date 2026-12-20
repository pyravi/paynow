"use client";

import { useEffect, useRef, useState } from "react";
import type { PublicConfig } from "@/types/api";

type Widget = {
  render: (el: HTMLElement, opts: Record<string, unknown>) => string | number;
};

const PROVIDERS: Record<string, { script: string; global: "turnstile" | "hcaptcha" | "grecaptcha" }> = {
  turnstile: { script: "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit", global: "turnstile" },
  hcaptcha: { script: "https://js.hcaptcha.com/1/api.js?render=explicit", global: "hcaptcha" },
  recaptcha: { script: "https://www.google.com/recaptcha/api.js?render=explicit", global: "grecaptcha" },
};

function loadScript(src: string) {
  return new Promise<void>((resolve, reject) => {
    if (document.querySelector(`script[src="${src}"]`)) return resolve();
    const s = document.createElement("script");
    s.src = src;
    s.async = true;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error("Could not load the captcha"));
    document.head.appendChild(s);
  });
}

/** Renders whichever captcha the server is configured for and reports the token (or null).
 *  To reset it, remount it with a new React `key`. */
export function Captcha({
  config,
  onToken,
}: {
  config: PublicConfig["captcha"];
  onToken: (token: string | null) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [mockChecked, setMockChecked] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (config.provider === "none" || config.provider === "mock") return;
    const info = PROVIDERS[config.provider];
    let cancelled = false;
    loadScript(info.script)
      .then(() => {
        const api = (window as unknown as Record<string, Widget | undefined>)[info.global];
        if (cancelled || !api || !box.current) return;
        api.render(box.current, {
          sitekey: config.site_key,
          callback: (t: string) => onToken(t),
          "expired-callback": () => onToken(null),
          "error-callback": () => onToken(null),
        });
      })
      .catch((e: Error) => setError(e.message));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config.provider, config.site_key]);

  if (config.provider === "none") return null;
  if (config.provider === "mock") {
    return (
      <label className="flex items-center gap-3 rounded-md border bg-muted/40 px-3 py-3 text-sm">
        <input
          type="checkbox"
          className="h-4 w-4"
          checked={mockChecked}
          onChange={(e) => {
            setMockChecked(e.target.checked);
            onToken(e.target.checked ? "dev-pass" : null);
          }}
        />
        <span>I&apos;m not a robot</span>
        <span className="ml-auto rounded bg-warning/15 px-2 py-0.5 text-[10px] font-semibold uppercase text-warning">
          Dev captcha
        </span>
      </label>
    );
  }
  return (
    <div>
      <div ref={box} />
      {error && <p role="alert" className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
