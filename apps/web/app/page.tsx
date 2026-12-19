"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useMe } from "@/hooks/use-auth";

export default function Home() {
  const { data: me, isLoading } = useMe();
  const router = useRouter();
  useEffect(() => {
    if (isLoading) return;
    router.replace(!me ? "/login" : me.user_type === "ADMIN" ? "/admin" : "/merchant");
  }, [me, isLoading, router]);
  return <div className="grid min-h-screen place-items-center text-sm text-muted-foreground">Loading…</div>;
}
