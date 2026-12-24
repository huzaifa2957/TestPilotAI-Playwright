import type { ReactNode } from "react";

/** Screen header: serif title, one-line description, mockup ID and one primary action (UI-4). */
export default function PageHeader({
  title,
  description,
  mockupId,
  action,
}: {
  title: string;
  description: string;
  mockupId: string;
  action?: ReactNode;
}) {
  return (
    <div className="mb-8 flex items-end justify-between gap-6 border-b border-line pb-6">
      <div>
        <p className="font-mono text-xs tracking-wider text-fg-muted" aria-label={`Mockup ${mockupId}`}>
          {mockupId}
        </p>
        <h1 className="mt-1 font-display text-4xl font-normal tracking-display text-fg">{title}</h1>
        <p className="mt-2 text-sm text-fg-2">{description}</p>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}
