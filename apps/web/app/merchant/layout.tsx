"use client";

import { AppShell } from "@/components/app-shell";
import { merchantNav } from "@/lib/nav";

export default function MerchantLayout({ children }: { children: React.ReactNode }) {
  return (
    <AppShell area="merchant" nav={merchantNav}>
      {children}
    </AppShell>
  );
}
