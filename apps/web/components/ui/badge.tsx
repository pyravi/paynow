import { cn } from "@/lib/utils";
import type { MerchantStatus } from "@/types/api";

const styles: Record<MerchantStatus, string> = {
  PENDING: "bg-warning/15 text-warning",
  ACTIVE: "bg-success/15 text-success",
  SUSPENDED: "bg-destructive/15 text-destructive",
  CLOSED: "bg-muted text-muted-foreground",
};

export function StatusBadge({ status }: { status: MerchantStatus }) {
  return (
    <span className={cn("inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold", styles[status])}>
      {status.charAt(0) + status.slice(1).toLowerCase()}
    </span>
  );
}
