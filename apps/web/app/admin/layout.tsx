"use client";

import { AppShell } from "@/components/app-shell";
import { adminNav } from "@/lib/nav";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <AppShell area="admin" nav={adminNav}>
      {children}
    </AppShell>
  );
}
