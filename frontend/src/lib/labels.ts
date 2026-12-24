// Human-readable labels for backend codes (UI-4: every status has text, not colour only).
import type { BadgeTone } from "../components/ui";
import type { SessionStatus, TestCategory, Verdict } from "../api/types";

/** Session-rule reason codes of POST /sessions (422) and POST /run (409) (FR6.4, FR6.7, CON-8). */
const REASONS: Record<string, string> = {
  authorization_not_confirmed: "Confirm that you own this API or are authorized to test it.",
  no_valid_specification: "The project has no valid specification. Upload one in API Setup.",
  base_url_missing: "The project has no base URL. Set it in API Setup.",
  empty_or_unknown_scope: "Select at least one operation or a call sequence that exists in the active spec.",
  no_generation_strategy: "Select at least one generation strategy (Schema rules or LLM-assisted).",
};

/** Text for a session-rule reason code (falls back to the code itself). */
export const reasonText = (code: string): string => REASONS[code] ?? code;

export const CATEGORIES: TestCategory[] = ["positive", "negative", "boundary", "multi_step"];

const CATEGORY_LABELS: Record<TestCategory, string> = {
  positive: "Positive",
  negative: "Negative",
  boundary: "Boundary",
  multi_step: "Multi-step",
};

/** Display label of a test category. */
export const categoryLabel = (c: TestCategory): string => CATEGORY_LABELS[c] ?? c;

export const VERDICTS: Verdict[] = ["PASS", "FAIL", "NO_RESPONSE"];

/** Badge tone and text of a verdict (FR7.2). */
export function verdictBadge(v: Verdict): { tone: BadgeTone; label: string } {
  if (v === "PASS") return { tone: "success", label: "PASS" };
  if (v === "FAIL") return { tone: "error", label: "FAIL" };
  return { tone: "warning", label: "NO RESPONSE" };
}

/** Badge tone and text of a session status. */
export function sessionStatusBadge(s: SessionStatus): { tone: BadgeTone; label: string } {
  if (s === "completed") return { tone: "success", label: "Completed" };
  if (s === "failed") return { tone: "error", label: "Failed" };
  if (s === "running") return { tone: "warning", label: "Running" };
  return { tone: "neutral", label: "Ready" };
}

/** Milliseconds as "123 ms" or "-" when absent. */
export const formatMs = (ms: number | null | undefined): string => (ms == null ? "-" : `${Math.round(ms)} ms`);
