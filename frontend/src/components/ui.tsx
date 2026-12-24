// Small UI primitives on the Prompt 21 design tokens (src/styles/tokens.css):
// ink primary buttons, teal accent for links/focus/selection, green/amber/red only for
// success/warning/error (UI-6), and every badge carries a text label (UI-7).
import { useEffect } from "react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-ink text-white border border-ink hover:bg-ink-hover hover:border-ink-hover",
  secondary: "bg-surface text-ink border border-line-strong hover:bg-subtle",
  ghost: "text-fg-2 border border-transparent hover:bg-subtle hover:text-fg",
};

/** Button; `primary` is solid ink with white text: one per screen (UI-4). */
export function Button({
  variant = "secondary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      className={`inline-flex items-center justify-center gap-2 rounded-ctl px-4 py-2 text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant]} ${className}`}
      {...props}
    />
  );
}

/** Shared classes of text inputs, selects and textareas. */
export const INPUT_CLASS =
  "w-full rounded-ctl border bg-surface px-3 py-2 text-sm text-fg outline-none transition-colors placeholder:text-fg-faint focus:border-teal-light/50 focus:ring-2 focus:ring-teal/25";

/** Labelled text input with its errors listed below the field (UI-6). */
export function TextField({
  label,
  errors,
  mono = false,
  id,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & {
  label: string;
  errors?: string[] | string | null;
  mono?: boolean;
}) {
  const list = errors == null ? [] : Array.isArray(errors) ? errors : [errors];
  const fieldId = id ?? `f-${label.toLowerCase().replace(/\W+/g, "-")}`;
  return (
    <div className="space-y-1.5">
      <label htmlFor={fieldId} className="block text-sm font-medium text-fg">
        {label}
      </label>
      <input
        id={fieldId}
        className={`${INPUT_CLASS} ${list.length ? "border-error/60" : "border-line-strong"} ${mono ? "font-mono" : ""}`}
        aria-invalid={list.length > 0}
        {...props}
      />
      {list.map((e) => (
        <p key={e} className="text-xs text-error-fg">
          {e}
        </p>
      ))}
    </div>
  );
}

const TONE_BOX = {
  error: "border-error/30 bg-error-tint text-error-fg",
  success: "border-success/30 bg-success-tint text-success-fg",
  warning: "border-warning/30 bg-warning-tint text-warning-fg",
} as const;

/** Banner for a form-level message (green / amber / red, UI-6). */
export function Alert({ tone, children }: { tone: "error" | "success" | "warning"; children: ReactNode }) {
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`rounded-ctl border px-3.5 py-2.5 text-sm ${TONE_BOX[tone]}`}>
      {children}
    </div>
  );
}

export type BadgeTone = "success" | "warning" | "error" | "neutral";

/** Status badge: colour plus a mandatory text label (UI-7). */
export function StatusBadge({ tone, label }: { tone: BadgeTone; label: string }) {
  const cls = {
    success: "bg-success-tint text-success-fg border-success/30",
    warning: "bg-warning-tint text-warning-fg border-warning/30",
    error: "bg-error-tint text-error-fg border-error/30",
    neutral: "bg-subtle text-fg-2 border-line-strong",
  }[tone];
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium ${cls}`}>
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden />
      {label}
    </span>
  );
}

/** HTTP method badge: small outlined mono tag (methods are not statuses, so no status colour). */
export function MethodBadge({ method }: { method: string }) {
  return (
    <span className="inline-block w-16 rounded-md border border-line-strong bg-surface px-1.5 py-0.5 text-center font-mono text-[11px] font-medium tracking-wide text-fg">
      {method.toUpperCase()}
    </span>
  );
}

/** White card section with an optional serif title. */
export function Card({ title, aside, children }: { title?: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-card border border-line bg-surface p-6">
      {title && (
        <div className="mb-4 flex items-center justify-between gap-4">
          <h2 className="font-display text-xl font-medium tracking-display">{title}</h2>
          {aside}
        </div>
      )}
      {children}
    </section>
  );
}

/** Modal dialog (closes on Escape or backdrop click). */
export function Dialog({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-band/40" onMouseDown={onClose}>
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="w-[480px] rounded-card border border-line bg-surface p-6 shadow-float"
        onMouseDown={(e) => e.stopPropagation()}
      >
        <h2 className="mb-4 font-display text-2xl font-medium tracking-display">{title}</h2>
        {children}
      </div>
    </div>
  );
}

/** Small inline spinner with an accessible label. */
export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-sm text-fg-2">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-line-strong border-t-teal" aria-hidden />
      {label}
    </span>
  );
}

/** Horizontal tab bar with a teal underline on the active tab; the caller renders the panel. */
export function Tabs<T extends string>({
  tabs,
  active,
  onChange,
}: {
  tabs: { id: T; label: string }[];
  active: T;
  onChange: (id: T) => void;
}) {
  return (
    <div role="tablist" className="mb-4 flex gap-1 border-b border-line-strong">
      {tabs.map((t) => (
        <button
          key={t.id}
          role="tab"
          aria-selected={t.id === active}
          onClick={() => onChange(t.id)}
          className={`-mb-px border-b-2 px-4 py-2 text-sm transition-colors ${
            t.id === active ? "border-teal font-medium text-fg" : "border-transparent text-fg-2 hover:text-fg"
          }`}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

/** Right-hand side drawer (closes on Escape or backdrop click). */
export function Drawer({
  title,
  onClose,
  children,
  width = "w-[640px]",
}: {
  title: ReactNode;
  onClose: () => void;
  children: ReactNode;
  width?: string;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-band/30" onMouseDown={onClose}>
      <aside
        role="dialog"
        aria-modal="true"
        className={`m-3 flex ${width} max-w-full flex-col rounded-card border border-line bg-surface shadow-float`}
        onMouseDown={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-line px-6 py-4">
          <div className="min-w-0 font-display text-xl font-medium tracking-display">{title}</div>
          <button className="rounded-ctl px-2 py-1 text-sm text-fg-2 hover:bg-subtle hover:text-fg" onClick={onClose}>
            Close
          </button>
        </div>
        <div className="flex-1 overflow-y-auto px-6 py-4">{children}</div>
      </aside>
    </div>
  );
}

/** Plain horizontal bar; the number is always printed next to it (UI-10). */
export function ProgressBar({ percent }: { percent: number }) {
  const p = Math.max(0, Math.min(100, percent));
  return (
    <div className="h-1.5 w-full rounded-full bg-subtle" aria-hidden>
      <div className="h-1.5 rounded-full bg-teal" style={{ width: `${p}%` }} />
    </div>
  );
}

/** Summary number card with a serif figure. */
export function StatCard({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="rounded-card border border-line bg-surface p-5">
      <p className="text-xs font-medium uppercase tracking-wider text-fg-2">{label}</p>
      <p className="mt-2 font-display text-3xl font-medium tracking-display">{value}</p>
      {hint && <p className="mt-1 text-xs text-fg-muted">{hint}</p>}
    </div>
  );
}

/**
 * Dark toast, bottom-right, dismissed after 3.5 s (UI-6). Render it while `message` is set;
 * `onDone` is called when it times out.
 */
export function Toast({ message, onDone }: { message: string; onDone: () => void }) {
  useEffect(() => {
    const t = window.setTimeout(onDone, 3500);
    return () => window.clearTimeout(t);
  }, [message, onDone]);
  return (
    <div
      role="status"
      className="fixed bottom-6 right-6 z-[60] max-w-sm rounded-card bg-band px-4 py-3 text-sm text-band-fg shadow-float"
    >
      {message}
    </div>
  );
}
