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

export function WorkflowBadge({ status }: { status: string }) {
  const tone =
    status === "APPROVED" ||
    status === "MATCHED" ||
    status === "CREDITED" ||
    status === "PAID" ||
    status === "SUCCEEDED" ||
    status === "SETTLED" ||
    status === "RESOLVED" ||
    status === "REFUNDED"
      ? "bg-success/15 text-success"
      : status === "REJECTED" || status === "FAILED"
        ? "bg-destructive/15 text-destructive"
        : status === "PENDING" ||
            status === "DRAFT" ||
            status === "UNKNOWN" ||
            status === "PROCESSING" ||
            status === "REFUND_PENDING" ||
            status === "OPEN"
          ? "bg-warning/15 text-warning"
          : "bg-muted text-muted-foreground";
  return (
    <span className={cn("inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold", tone)}>
      {status.charAt(0) + status.slice(1).toLowerCase()}
    </span>
  );
}
