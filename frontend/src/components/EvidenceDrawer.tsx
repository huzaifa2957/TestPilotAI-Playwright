import { useEffect, useState } from "react";
import { getResult } from "../api/endpoints";
import type { ResultDetailOut, ResultRowOut } from "../api/types";
import { formatMs, verdictBadge } from "../lib/labels";
import { Alert, Drawer, Spinner, StatusBadge } from "./ui";

const show = (v: unknown): string => {
  if (v === null || v === undefined) return "-";
  if (typeof v === "string") return v;
  return JSON.stringify(v);
};

function Pre({ value }: { value: unknown }) {
  if (value === undefined || value === null || value === "") return <p className="text-xs text-fg-muted">(empty)</p>;
  return (
    <pre className="max-h-64 overflow-auto rounded-ctl border border-line bg-subtle p-3 font-mono text-xs leading-relaxed text-fg">
      {typeof value === "string" ? value : JSON.stringify(value, null, 2)}
    </pre>
  );
}

function Headers({ headers }: { headers?: Record<string, string> }) {
  const entries = Object.entries(headers ?? {});
  if (!entries.length) return <p className="text-xs text-fg-muted">(no headers)</p>;
  return (
    <table className="w-full font-mono text-xs">
      <tbody>
        {entries.map(([k, v]) => (
          <tr key={k} className="border-t border-line">
            <td className="w-48 py-1 pr-3 align-top text-fg-muted">{k}</td>
            <td className="break-all py-1">{v}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/**
 * Evidence drawer (FR7.3): masked request, masked response and the assertion comparison.
 * The backend masks every credential before storing evidence (CON-9, SEC-4); the UI shows it as is.
 */
export default function EvidenceDrawer({
  sessionId,
  row,
  initialResultId,
  onClose,
}: {
  sessionId: number;
  row: ResultRowOut;
  initialResultId: number;
  onClose: () => void;
}) {
  const [resultId, setResultId] = useState(initialResultId);
  const [detail, setDetail] = useState<ResultDetailOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => setResultId(initialResultId), [initialResultId]);

  useEffect(() => {
    let cancelled = false;
    setDetail(null);
    setError(null);
    getResult(sessionId, resultId)
      .then((d) => !cancelled && setDetail(d))
      .catch((err: Error) => !cancelled && setError(err.message));
    return () => {
      cancelled = true;
    };
  }, [sessionId, resultId]);

  const badge = detail ? verdictBadge(detail.verdict) : null;

  return (
    <Drawer
      onClose={onClose}
      title={
        <div>
          <p className="truncate">{row.test_name}</p>
          <p className="font-mono text-xs font-normal text-fg-muted">{detail?.operation ?? row.operation}</p>
        </div>
      }
    >
      {row.steps.length > 0 && (
        <div className="mb-4 flex flex-wrap gap-1" aria-label="Steps">
          {row.steps.map((s) => (
            <button
              key={s.result_id}
              onClick={() => setResultId(s.result_id)}
              className={`rounded border px-2 py-1 font-mono text-xs ${
                s.result_id === resultId ? "border-ink bg-ink text-white" : "border-line-strong hover:bg-subtle"
              }`}
              title={`${s.operation}: ${s.verdict}`}
            >
              {s.step_index + 1}. {s.operation} · {s.verdict}
            </button>
          ))}
        </div>
      )}
      {error && <Alert tone="error">{error}</Alert>}
      {!detail && !error && <Spinner />}
      {detail && badge && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <StatusBadge tone={badge.tone} label={badge.label} />
            <span>
              Status <span className="font-mono">{detail.status_code ?? "none"}</span>
            </span>
            <span>Latency {formatMs(detail.latency_ms)}</span>
          </div>
          {detail.verdict_reason && (
            <Alert tone={detail.verdict === "PASS" ? "success" : detail.verdict === "FAIL" ? "error" : "warning"}>
              {detail.verdict_reason}
            </Alert>
          )}

          <section>
            <h3 className="mb-2 font-display tracking-display font-medium">Assertions</h3>
            <table className="w-full text-left text-xs">
              <thead className="text-fg-2">
                <tr>
                  <th className="py-1 pr-2 font-medium">Assertion</th>
                  <th className="py-1 pr-2 font-medium">Expected</th>
                  <th className="py-1 pr-2 font-medium">Actual</th>
                  <th className="py-1 pr-2 font-medium">Result</th>
                  <th className="py-1 font-medium">Message</th>
                </tr>
              </thead>
              <tbody>
                {detail.assertions.map((a, i) => (
                  <tr key={`${a.assertion}-${i}`} className="border-t border-line align-top">
                    <td className="py-1 pr-2 font-mono">{a.assertion}</td>
                    <td className="max-w-[120px] break-words py-1 pr-2 font-mono">{show(a.expected)}</td>
                    <td className="max-w-[120px] break-words py-1 pr-2 font-mono">{show(a.actual)}</td>
                    <td className="py-1 pr-2">
                      <StatusBadge tone={a.passed ? "success" : "error"} label={a.passed ? "pass" : "fail"} />
                    </td>
                    <td className="py-1">{a.message}</td>
                  </tr>
                ))}
                {detail.assertions.length === 0 && (
                  <tr>
                    <td colSpan={5} className="py-1 text-fg-muted">
                      No assertions recorded.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </section>

          <section>
            <h3 className="mb-2 font-display tracking-display font-medium">Request (masked)</h3>
            <p className="mb-2 break-all font-mono text-xs">
              <span className="font-semibold">{show(detail.request.method)}</span> {show(detail.request.url)}
            </p>
            <Headers headers={detail.request.headers} />
            <div className="mt-2">
              <Pre value={detail.request.body} />
            </div>
          </section>

          <section>
            <h3 className="mb-2 font-display tracking-display font-medium">Response (masked)</h3>
            {detail.response ? (
              <>
                <p className="mb-2 font-mono text-xs">Status {show(detail.response.status)}</p>
                <Headers headers={detail.response.headers} />
                <div className="mt-2">
                  <Pre value={detail.response.body} />
                </div>
              </>
            ) : (
              <p className="text-xs text-fg-muted">No response was received.</p>
            )}
          </section>
        </div>
      )}
    </Drawer>
  );
}
