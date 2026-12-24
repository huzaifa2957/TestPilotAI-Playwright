import { Link } from "react-router-dom";

/**
 * Original TestPilot AI mark: one producer node feeding two consumer nodes, a tiny
 * Operation Dependency Graph (Prompt 21). Drawn for this project; not based on any other logo.
 */
export function LogoMark({ size = 28, inverted = false }: { size?: number; inverted?: boolean }) {
  const bg = inverted ? "#F5F5F4" : "#0B0E0E";
  const fg = inverted ? "#0B0E0E" : "#FFFFFF";
  const accent = inverted ? "#1F6A75" : "#5FB3BE";
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
      <rect width="32" height="32" rx="8" fill={bg} />
      <path d="M10 16 L21 9.5 M10 16 L21 22.5" stroke={accent} strokeWidth="2" strokeLinecap="round" />
      <circle cx="10" cy="16" r="3.5" fill={fg} />
      <circle cx="21.5" cy="9.5" r="3" fill={accent} />
      <circle cx="21.5" cy="22.5" r="3" fill="none" stroke={fg} strokeWidth="2" />
    </svg>
  );
}

/** Mark + "TestPilot AI" wordmark, optionally linking somewhere. */
export default function Logo({ to, inverted = false }: { to?: string; inverted?: boolean }) {
  const body = (
    <span className="inline-flex items-center gap-2.5">
      <LogoMark inverted={inverted} />
      <span className={`font-display text-xl font-medium tracking-display ${inverted ? "text-band-fg" : "text-fg"}`}>
        TestPilot AI
      </span>
    </span>
  );
  return to ? (
    <Link to={to} aria-label="TestPilot AI home" className="rounded-ctl">
      {body}
    </Link>
  ) : (
    body
  );
}
