"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { LogOut, Menu, ShieldCheck, X } from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { useMe } from "@/hooks/use-auth";
import type { NavItem } from "@/lib/nav";
import { Button } from "@/components/ui/button";

export function AppShell({
  area,
  nav,
  children,
}: {
  area: "admin" | "merchant";
  nav: NavItem[];
  children: React.ReactNode;
}) {
  const { data: me, isLoading } = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (isLoading) return;
    if (!me) router.replace("/login");
    else if (me.user_type.toLowerCase() !== area) router.replace(me.user_type === "ADMIN" ? "/admin" : "/merchant");
  }, [me, isLoading, area, router]);

  if (isLoading || !me || me.user_type.toLowerCase() !== area) {
    return <div className="grid min-h-screen place-items-center text-sm text-muted-foreground">Loading…</div>;
  }

  async function logout() {
    await api("/auth/logout", { method: "POST" }).catch(() => undefined);
    qc.clear();
    router.replace("/login");
  }

  const isActive = (href: string) => (href === `/${area}` ? pathname === href : pathname.startsWith(href));

  const sidebar = (
    <nav aria-label="Main" className="flex-1 space-y-0.5 overflow-y-auto px-3 pb-4">
      {nav.map((item) =>
        item.href ? (
          <Link
            key={item.label}
            href={item.href}
            className={cn(
              "block rounded-md px-3 py-2 text-sm",
              isActive(item.href) ? "bg-white/15 font-semibold text-white" : "text-sidebar-foreground/85 hover:bg-white/10",
            )}
          >
            {item.label}
          </Link>
        ) : (
          <div
            key={item.label}
            aria-disabled="true"
            className="flex items-center justify-between gap-3 rounded-md px-3 py-2 text-sm text-sidebar-foreground/40"
          >
            <span className="min-w-0">{item.label}</span>
            <span className="shrink-0 rounded bg-white/10 px-1.5 py-0.5 text-[10px] uppercase tracking-wide">Soon</span>
          </div>
        ),
      )}
    </nav>
  );

  const brand = (
    <div className="flex items-center gap-2 px-5 py-5 text-white">
      <ShieldCheck className="h-6 w-6 text-emerald-400" aria-hidden />
      <div className="leading-tight">
        <div className="font-semibold">BBPS Platform</div>
        <div className="text-xs text-sidebar-foreground/60">{area === "admin" ? "Operations console" : "Merchant portal"}</div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[17rem_1fr]">
      <aside className="sticky top-0 hidden h-screen flex-col bg-sidebar text-sidebar-foreground lg:flex">
        {brand}
        {sidebar}
      </aside>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true">
          <div className="absolute inset-0 bg-black/50" onClick={() => setOpen(false)} />
          <aside
            className="relative flex h-full w-72 flex-col bg-sidebar text-sidebar-foreground"
            onClick={(e) => {
              if ((e.target as HTMLElement).closest("a")) setOpen(false);
            }}
          >
            <button className="absolute right-3 top-4 text-white" onClick={() => setOpen(false)} aria-label="Close menu">
              <X className="h-5 w-5" />
            </button>
            {brand}
            {sidebar}
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b bg-card px-4 py-3 lg:px-8">
          <button className="lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu">
            <Menu className="h-5 w-5" />
          </button>
          <div className="ml-auto flex items-center gap-3">
            <div className="text-right text-sm leading-tight">
              <div className="font-medium">{me.full_name}</div>
              <div className="text-xs text-muted-foreground">{me.roles.join(", ").replaceAll("_", " ").toLowerCase()}</div>
            </div>
            <Button variant="outline" size="sm" onClick={logout}>
              <LogOut className="h-4 w-4" aria-hidden /> Sign out
            </Button>
          </div>
        </header>
        <main className="flex-1 p-4 lg:p-8">{children}</main>
      </div>
    </div>
  );
}
