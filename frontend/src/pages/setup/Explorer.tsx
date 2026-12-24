import { useMemo, useState } from "react";
import type { ExplorerOperation, ExplorerOut } from "../../api/types";
import { Card, MethodBadge } from "../../components/ui";

function schemaType(schema: Record<string, unknown> | null): string {
  if (!schema) return "—";
  const t = schema.type;
  if (typeof t === "string") {
    if (t === "array" && schema.items && typeof schema.items === "object") {
      return `array<${schemaType(schema.items as Record<string, unknown>)}>`;
    }
    return schema.format ? `${t} (${schema.format})` : t;
  }
  return "object";
}

function OperationRow({ op }: { op: ExplorerOperation }) {
  const [open, setOpen] = useState(false);
  const security = op.security.length === 0 ? "none" : op.security.map((req) => Object.keys(req).join(" + ") || "none").join(" | ");
  return (
    <li className="border-b border-line last:border-0">
      <button
        className="flex w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-subtle"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
      >
        <MethodBadge method={op.method} />
        <span className="font-mono text-sm">{op.path}</span>
        <span className="truncate text-sm text-fg-muted">{op.summary}</span>
        <span className="ml-auto text-xs text-fg-muted">{open ? "▲" : "▼"}</span>
      </button>
      {open && (
        <div className="space-y-4 bg-subtle/60 px-4 pb-4 pt-2 text-sm">
          {op.operation_id && (
            <p className="text-xs text-fg-muted">
              operationId <span className="font-mono text-fg">{op.operation_id}</span>
            </p>
          )}
          <div>
            <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-fg-muted">Parameters</h4>
            {op.parameters.length === 0 ? (
              <p className="text-fg-muted">No parameters.</p>
            ) : (
              <table className="w-full rounded border border-line bg-surface text-left">
                <thead className="text-xs text-fg-2">
                  <tr className="border-b border-line">
                    <th className="px-3 py-1.5 font-medium">Name</th>
                    <th className="px-3 py-1.5 font-medium">In</th>
                    <th className="px-3 py-1.5 font-medium">Type</th>
                    <th className="px-3 py-1.5 font-medium">Required</th>
                  </tr>
                </thead>
                <tbody>
                  {op.parameters.map((p) => (
                    <tr key={`${p.location}:${p.name}`} className="border-b border-line last:border-0">
                      <td className="px-3 py-1.5 font-mono">{p.name}</td>
                      <td className="px-3 py-1.5">{p.location}</td>
                      <td className="px-3 py-1.5 font-mono text-xs">{schemaType(p.schema)}</td>
                      <td className="px-3 py-1.5">{p.required ? "yes" : "no"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
          <div>
            <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-fg-muted">Responses</h4>
            <ul className="space-y-0.5">
              {Object.entries(op.responses).map(([code, r]) => (
                <li key={code}>
                  <span className="inline-block w-16 font-mono">{code}</span>
                  <span className="text-fg-2">{r.description}</span>
                </li>
              ))}
            </ul>
          </div>
          <p className="text-xs text-fg-muted">
            Security <span className="font-mono text-fg">{security}</span>
          </p>
        </div>
      )}
    </li>
  );
}

/** M08 Operation explorer (FR4.5): operations grouped by tag, plus the security schemes. */
export default function Explorer({ data }: { data: ExplorerOut }) {
  const groups = useMemo(() => {
    const map = new Map<string, ExplorerOperation[]>();
    for (const op of data.operations) {
      for (const tag of op.tags.length ? op.tags : ["untagged"]) {
        if (!map.has(tag)) map.set(tag, []);
        map.get(tag)!.push(op);
      }
    }
    return [...map.entries()];
  }, [data]);
  const schemes = Object.entries(data.security_schemes);

  return (
    <div className="space-y-4">
      <div className="flex items-baseline gap-3">
        <h2 className="font-display tracking-display text-xl font-medium">Operation explorer</h2>
        <span className="rounded border border-line-strong px-1.5 py-0.5 font-mono text-xs text-fg-muted">M08</span>
        <span className="text-sm text-fg-2">
          <span className="font-mono">{data.operations.length}</span> operations · format{" "}
          <span className="font-mono">{data.format}</span>
        </span>
      </div>
      <div className="grid grid-cols-[1fr_300px] items-start gap-4">
        <div className="space-y-4">
          {groups.map(([tag, ops]) => (
            <section key={tag} className="overflow-hidden rounded-card border border-line bg-surface">
              <h3 className="border-b border-line bg-subtle px-4 py-2 font-display tracking-display text-sm font-medium">
                {tag} <span className="font-mono text-xs text-fg-2">({ops.length})</span>
              </h3>
              <ul>
                {ops.map((op) => (
                  <OperationRow key={op.key} op={op} />
                ))}
              </ul>
            </section>
          ))}
        </div>
        <Card title="Security schemes">
          {schemes.length === 0 ? (
            <p className="text-sm text-fg-muted">None declared.</p>
          ) : (
            <ul className="space-y-3 text-sm">
              {schemes.map(([name, s]) => (
                <li key={name}>
                  <p className="font-mono font-medium">{name}</p>
                  <p className="text-fg-2">
                    {String(s.type ?? "")}
                    {s.scheme ? ` · ${String(s.scheme)}` : ""}
                    {s.in ? ` · ${String(s.in)}: ${String(s.name ?? "")}` : ""}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
