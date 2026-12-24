import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { getCoverage, getProject } from "../api/endpoints";
import type { CoverageMetric, CoverageOut } from "../api/types";
import { useSetBreadcrumb } from "../components/AppLayout";
import PageHeader from "../components/PageHeader";
import { Alert, Button, Card, ProgressBar, Spinner, StatusBadge } from "../components/ui";

const METRICS: { key: keyof Pick<CoverageOut, "operation" | "path" | "parameter" | "value_partition" | "status_code">; label: string; help: string }[] = [
  { key: "operation", label: "Operation", help: "Operations that received a response" },
  { key: "path", label: "Path", help: "Paths with at least one exercised operation" },
  { key: "parameter", label: "Parameter", help: "Documented parameters that were sent" },
  { key: "value_partition", label: "Value partition", help: "Equivalence partitions exercised" },
  { key: "status_code", label: "Status-code pairs", help: "Documented operation-status pairs observed" },
];

/** Metric card: percentage AND numerator/denominator (USE-5), bar with its number (UI-10). */
function MetricCard({ label, help, metric }: { label: string; help: string; metric: CoverageMetric }) {
  return (
    <div className="rounded-card border border-line bg-surface p-5">
      <p className="text-xs font-medium uppercase tracking-wider text-fg-2">{label}</p>
      <p className="mt-3 font-display text-4xl font-normal xl:text-5xl tracking-display">{metric.percent.toFixed(1)}%</p>
      <p className="mb-3 mt-1 font-mono text-sm text-fg-2" aria-label={`${metric.covered} covered of ${metric.total}`}>
        {metric.covered} / {metric.total}
      </p>
      <ProgressBar percent={metric.percent} />
      <p className="mt-2 text-xs text-fg-muted">{help}</p>
    </div>
  );
}

/** Strip the "METHOD /path|" prefix from a partition key for display. */
const partitionLabel = (key: string, op: string): string => (key.startsWith(`${op}|`) ? key.slice(op.length + 1) : key);

/** M17 Coverage (FR10.1, FR10.2, FR10.4): five black-box metrics and the per-operation view. */
export default function Coverage() {
  const projectId = Number(useParams().id);
  const [params] = useSearchParams();
  const sessionParam = params.get("session");
  const sessionId = sessionParam ? Number(sessionParam) : undefined;
  const navigate = useNavigate();
  const setCrumbs = useSetBreadcrumb();

  const [data, setData] = useState<CoverageOut | null>(null);
  const [error, setError] = useState<{ message: string; noSpec: boolean } | null>(null);

  useEffect(() => {
    let cancelled = false;
    getProject(projectId)
      .then((p) => !cancelled && setCrumbs([p.name, "Coverage"]))
      .catch(() => !cancelled && setCrumbs(["Coverage"]));
    setData(null);
    setError(null);
    getCoverage(projectId, sessionId)
      .then((c) => !cancelled && setData(c))
      .catch((err: Error) => {
        if (cancelled) return;
        const noSpec = err instanceof ApiError && err.status === 409;
        const notFound = err instanceof ApiError && err.status === 404;
        setError({
          message: noSpec ? "This project has no valid specification yet." : notFound ? "Session not found for this project." : err.message,
          noSpec,
        });
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, sessionId, setCrumbs]);

  const header = (
    <PageHeader
      title="Coverage"
      description={
        sessionId ? `Black-box API coverage of session #${sessionId}.` : "Black-box API coverage of all sessions on the active specification."
      }
      mockupId="M17"
      action={
        sessionId ? (
          <Button variant="primary" onClick={() => navigate(`/sessions/${sessionId}/results`)}>
            View results
          </Button>
        ) : undefined
      }
    />
  );

  if (error) {
    return (
      <div>
        {header}
        <Alert tone={error.noSpec ? "warning" : "error"}>
          {error.message}{" "}
          {error.noSpec && (
            <Link className="font-medium text-teal underline underline-offset-2" to={`/projects/${projectId}/setup`}>
              Upload a specification in API Setup
            </Link>
          )}
        </Alert>
      </div>
    );
  }
  if (!data) {
    return (
      <div>
        {header}
        <Spinner />
      </div>
    );
  }

  const undocumented = new Set(data.undocumented_observed.map((u) => `${u.operation_key}|${u.status_code}`));

  return (
    <div>
      {header}
      {data.session_ids.length === 0 && (
        <div className="mb-4">
          <Alert tone="warning">
            No completed session yet: every metric is 0.{" "}
            <Link className="font-medium text-teal underline underline-offset-2" to={`/projects/${projectId}/sessions/new`}>
              Start a test session
            </Link>
          </Alert>
        </div>
      )}
      <div className="mb-6 grid grid-cols-5 gap-3">
        {METRICS.map((m) => (
          <MetricCard key={m.key} label={m.label} help={m.help} metric={data[m.key]} />
        ))}
      </div>

      <Card title="Per-operation coverage" aside={<span className="text-xs text-fg-muted">hover a partition count to list them</span>}>
        <table className="w-full text-left text-sm">
          <thead className="bg-subtle text-xs text-fg-2">
            <tr>
              <th className="py-2 font-medium">Operation</th>
              <th className="py-2 font-medium">Exercised</th>
              <th className="py-2 font-medium">Partitions covered</th>
              <th className="py-2 font-medium">Observed status codes</th>
              <th className="py-2 font-medium">Documented status codes</th>
            </tr>
          </thead>
          <tbody>
            {data.per_operation.map((op) => {
              const pct = op.partitions_total ? (op.partitions_covered.length / op.partitions_total) * 100 : 0;
              const tooltip = op.partitions_covered.length
                ? op.partitions_covered.map((k) => partitionLabel(k, op.operation_key)).join("\n")
                : "No partitions covered";
              return (
                <tr key={op.operation_key} className="border-t border-line align-top">
                  <td className="py-2 font-mono text-xs">{op.operation_key}</td>
                  <td className="py-2">
                    <StatusBadge tone={op.exercised ? "success" : "neutral"} label={op.exercised ? "Yes" : "No"} />
                  </td>
                  <td className="py-2">
                    <div className="flex w-44 items-center gap-2" title={tooltip}>
                      <span className="w-12 cursor-help font-mono text-xs underline decoration-dotted">
                        {op.partitions_covered.length}/{op.partitions_total}
                      </span>
                      <ProgressBar percent={pct} />
                    </div>
                  </td>
                  <td className="py-2">
                    <div className="flex flex-wrap gap-1">
                      {op.observed_statuses.length === 0 && <span className="text-xs text-fg-muted">none</span>}
                      {op.observed_statuses.map((code) => {
                        const isDoc = !undocumented.has(`${op.operation_key}|${code}`);
                        return (
                          <span
                            key={code}
                            className={`rounded border px-1.5 py-0.5 font-mono text-xs ${
                              isDoc ? "border-line-strong bg-subtle" : "border-error/30 bg-error-tint text-error-fg"
                            }`}
                            title={isDoc ? "Documented" : "Undocumented (not counted)"}
                          >
                            {code}
                            {!isDoc && " undocumented"}
                          </span>
                        );
                      })}
                    </div>
                  </td>
                  <td className="py-2">
                    <div className="flex flex-wrap gap-1">
                      {op.documented_statuses.map((code) => (
                        <span key={code} className="rounded border border-line px-1.5 py-0.5 font-mono text-xs text-fg-2">
                          {code}
                        </span>
                      ))}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>

      <div className="mt-4">
        <Card title="Undocumented status codes observed">
          {data.undocumented_observed.length === 0 ? (
            <p className="text-sm text-fg-muted">None.</p>
          ) : (
            <>
              <p className="mb-2 text-xs text-fg-muted">Observed but not in the specification; not counted in the status-code metric (FR10.2).</p>
              <ul className="space-y-1 font-mono text-xs">
                {data.undocumented_observed.map((u) => (
                  <li key={`${u.operation_key}|${u.status_code}`}>
                    {u.operation_key} → <span className="text-error-fg">{u.status_code}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </Card>
      </div>
    </div>
  );
}
