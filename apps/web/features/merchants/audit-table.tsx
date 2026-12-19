import { Table, Td, Th } from "@/components/ui/table";
import { formatDate } from "@/lib/utils";
import type { AuditLog } from "@/types/api";

export function AuditTable({ items, showEntity = true }: { items: AuditLog[]; showEntity?: boolean }) {
  if (items.length === 0) return <p className="p-5 text-sm text-muted-foreground">No audit events yet.</p>;
  return (
    <Table>
      <thead>
        <tr>
          <Th>When</Th>
          <Th>Action</Th>
          {showEntity && <Th>Entity</Th>}
          <Th>Actor</Th>
          <Th>Details</Th>
        </tr>
      </thead>
      <tbody>
        {items.map((l) => (
          <tr key={l.id}>
            <Td className="whitespace-nowrap">{formatDate(l.occurred_at)}</Td>
            <Td className="font-medium">{l.action}</Td>
            {showEntity && (
              <Td>
                {l.entity_type}
                {l.entity_id ? <span className="block max-w-[10rem] truncate text-xs text-muted-foreground">{l.entity_id}</span> : null}
              </Td>
            )}
            <Td>{l.actor_user_id ? <span className="font-mono text-xs">{l.actor_user_id.slice(0, 8)}</span> : l.actor_type.toLowerCase()}</Td>
            <Td>
              {l.before || l.after || l.meta ? (
                <details>
                  <summary className="cursor-pointer text-primary">View</summary>
                  <pre className="mt-2 max-w-md overflow-x-auto rounded bg-muted p-2 text-xs">
                    {JSON.stringify({ before: l.before, after: l.after, meta: l.meta }, null, 2)}
                  </pre>
                </details>
              ) : (
                <span className="text-muted-foreground">-</span>
              )}
            </Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}
