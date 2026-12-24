import { Fragment, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { getLog, getProject, getResourcePool, getSession, getSummary, listResults } from "../api/endpoints";
import type {
  LogEntryOut,
  PoolEntryOut,
  ResultRowOut,
  SessionDetailOut,
  SessionSummaryOut,
  TestCategory,
  Verdict,
} from "../api/types";
import { useProjectNav, useSetBreadcrumb } from "../components/AppLayout";
import EvidenceDrawer from "../components/EvidenceDrawer";
import PageHeader from "../components/PageHeader";
import { Alert, Button, Spinner, StatCard, StatusBadge, Tabs } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { CATEGORIES, VERDICTS, categoryLabel, formatMs, sessionStatusBadge, verdictBadge } from "../lib/labels";

type Tab = "results" | "log" | "pool";

/** M12 Functional Results (FR7.1-FR7.4) with the resource-pool snapshot (FR5.4). */
export default function Results() {
  const sessionId = Number(useParams().id);
  const navigate = useNavigate();
  const setCrumbs = useSetBreadcrumb();
  const { setProjectId } = useProjectNav();

  const [session, setSession] = useState<SessionDetailOut | null>(null);
  const [summary, setSummary] = useState<SessionSummaryOut | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("results");

  const [verdict, setVerdict] = useState<Verdict | "">("");
  const [category, setCategory] = useState<TestCategory | "">("");
  const [rows, setRows] = useState<ResultRowOut[] | null>(null);
  const [rowsError, setRowsError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const [open, setOpen] = useState<{ row: ResultRowOut; resultId: number } | null>(null);

  const [log, setLog] = useState<LogEntryOut[] | null>(null);
  const [pool, setPool] = useState<PoolEntryOut[] | null>(null);
  const [sideError, setSideError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setSession(null);
    setSummary(null);
    setLog(null);
    setPool(null);
    setLoadError(null);
    Promise.all([getSession(sessionId), getSummary(sessionId)])
      .then(([s, sum]) => {
        if (cancelled) return;
        setSession(s);
        setSummary(sum);
        setProjectId(s.project_id);
        getProject(s.project_id)
          .then((p) => !cancelled && setCrumbs([p.name, `Session #${s.id}`, "Functional Results"]))
          .catch(() => undefined);
      })
      .catch((err: Error) => {
        if (cancelled) return;
        setLoadError(err instanceof ApiError && err.status === 404 ? "Session not found" : err.message);
      });
    setCrumbs([`Session #${sessionId}`, "Functional Results"]);
    return () => {
      cancelled = true;
    };
  }, [sessionId, setCrumbs, setProjectId]);

  useEffect(() => {
    let cancelled = false;
    setRows(null);
    setRowsError(null);
    listResults(sessionId, { verdict: verdict || undefined, category: category || undefined })
      .then((r) => !cancelled && setRows(r))
      .catch((err: Error) => !cancelled && setRowsError(err.message));
    return () => {
      cancelled = true;
    };
  }, [sessionId, verdict, category]);

  useEffect(() => {
    let cancelled = false;
    setSideError(null);
    if (tab === "log" && log === null) {
      getLog(sessionId)
        .then((l) => !cancelled && setLog(l))
        .catch((err: Error) => !cancelled && setSideError(err.message));
    }
    if (tab === "pool" && pool === null) {
      getResourcePool(sessionId)
        .then((p) => !cancelled && setPool(p.entries))
        .catch((err: Error) => !cancelled && setSideError(err.message));
    }
    return () => {
      cancelled = true;
    };
  }, [tab, sessionId, log, pool]);

  function openRow(row: ResultRowOut) {
    if (row.result_id != null) {
      setOpen({ row, resultId: row.result_id });
    } else if (row.steps.length) {
      const failing = row.steps.find((s) => s.verdict !== "PASS") ?? row.steps[0];
      setOpen({ row, resultId: failing.result_id });
    }
  }

  const statusBadge = session ? sessionStatusBadge(session.status) : null;

  const header = (
    <PageHeader
      title="Functional Results"
      description="Verdicts of every executed test, with masked evidence, the execution log and the resource pool."
      mockupId="M12"
      action={
        session ? (
          <Button variant="primary" onClick={() => navigate(`/projects/${session.project_id}/coverage?session=${session.id}`)}>
            View coverage
          </Button>
        ) : undefined
      }
    />
  );

  if (loadError) {
    return (
      <div>
        {header}
        <Alert tone="error">{loadError}</Alert>
      </div>
    );
  }
  if (!session || !summary || !statusBadge) {
    return (
      <div>
        {header}
        <Spinner />
      </div>
    );
  }

  return (
    <div>
      {header}
      <div className="mb-4 flex flex-wrap items-center gap-3 text-sm text-fg-2">
        <span className="font-medium text-fg">Session #{session.id}</span>
        <StatusBadge tone={statusBadge.tone} label={statusBadge.label} />
        <span>Created {formatDateTime(session.created_at)}</span>
        <span>· Categories: {session.categories.map(categoryLabel).join(", ")}</span>
        {session.authorization_confirmed_at && (
          <span>· Authorization confirmed {formatDateTime(session.authorization_confirmed_at)}</span>
        )}
      </div>

      {(summary.warnings ?? []).length > 0 && (
        <div className="mb-4 space-y-2">
          {(summary.warnings ?? []).map((w) => (
            <Alert key={w} tone="warning">
              {w}
            </Alert>
          ))}
        </div>
      )}

      <div className="mb-6 grid grid-cols-5 gap-3">
        <StatCard label="Total" value={summary.total} />
        <StatCard label="Passed" value={<span className="text-success-fg">{summary.passed}</span>} />
        <StatCard label="Failed" value={<span className="text-error-fg">{summary.failed}</span>} />
        <StatCard label="No response" value={<span className="text-warning-fg">{summary.no_response}</span>} />
        <StatCard
          label="Duration"
          value={summary.duration_ms == null ? "-" : `${(summary.duration_ms / 1000).toFixed(2)} s`}
        />
      </div>

      {session.status === "failed" && (
        <div className="mb-4">
          <Alert tone="error">The run ended with an error. Results below may be incomplete; see the Log tab.</Alert>
        </div>
      )}

      <Tabs<Tab>
        tabs={[
          { id: "results", label: "Results" },
          { id: "log", label: "Log" },
          { id: "pool", label: "Resource pool" },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === "results" && (
        <div className="rounded-card border border-line bg-surface">
          <div className="flex items-center gap-4 border-b border-line px-4 py-3 text-sm">
            <label className="flex items-center gap-2">
              Verdict
              <select
                className="rounded-ctl border border-line-strong bg-surface px-2 py-1"
                value={verdict}
                onChange={(e) => setVerdict(e.target.value as Verdict | "")}
              >
                <option value="">All</option>
                {VERDICTS.map((v) => (
                  <option key={v} value={v}>
                    {verdictBadge(v).label}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex items-center gap-2">
              Category
              <select
                className="rounded-ctl border border-line-strong bg-surface px-2 py-1"
                value={category}
                onChange={(e) => setCategory(e.target.value as TestCategory | "")}
              >
                <option value="">All</option>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {categoryLabel(c)}
                  </option>
                ))}
              </select>
            </label>
            <span className="ml-auto text-xs text-fg-muted">
              {rows ? `${rows.length} tests` : ""} · click a row for evidence
            </span>
          </div>
          {rowsError && (
            <div className="p-4">
              <Alert tone="error">{rowsError}</Alert>
            </div>
          )}
          {!rows && !rowsError && (
            <div className="p-4">
              <Spinner />
            </div>
          )}
          {rows && (
            <table className="w-full text-left text-sm">
              <thead className="bg-subtle text-xs text-fg-2">
                <tr>
                  <th className="px-4 py-2 font-medium">Test</th>
                  <th className="px-2 py-2 font-medium">Operation</th>
                  <th className="px-2 py-2 font-medium">Category</th>
                  <th className="px-2 py-2 font-medium">Expected</th>
                  <th className="px-2 py-2 font-medium">Actual</th>
                  <th className="px-2 py-2 font-medium">Verdict</th>
                  <th className="px-4 py-2 text-right font-medium">Latency</th>
                </tr>
              </thead>
              <tbody>
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={7} className="px-4 py-6 text-center text-fg-muted">
                      No tests match the filters.
                    </td>
                  </tr>
                )}
                {rows.map((r) => {
                  const b = verdictBadge(r.verdict);
                  const isOpen = expanded.has(r.test_case_id);
                  return (
                    <Fragment key={r.test_case_id}>
                      <tr
                        className="cursor-pointer border-t border-line align-top hover:bg-subtle"
                        onClick={() => openRow(r)}
                      >
                        <td className="px-4 py-2">
                          <div className="flex items-start gap-2">
                            {r.steps.length > 0 && (
                              <button
                                className="font-mono text-xs text-fg-muted hover:text-fg"
                                aria-label={isOpen ? "Hide steps" : "Show steps"}
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setExpanded((s) => {
                                    const n = new Set(s);
                                    if (n.has(r.test_case_id)) n.delete(r.test_case_id);
                                    else n.add(r.test_case_id);
                                    return n;
                                  });
                                }}
                              >
                                {isOpen ? "▾" : "▸"}
                              </button>
                            )}
                            <div className="min-w-0">
                              <p className="break-words">{r.test_name}</p>
                              {r.verdict !== "PASS" && r.verdict_reason && (
                                <p className="mt-0.5 text-xs text-error-fg">{r.verdict_reason}</p>
                              )}
                            </div>
                          </div>
                        </td>
                        <td className="px-2 py-2 font-mono text-xs">{r.operation}</td>
                        <td className="px-2 py-2 text-xs">{categoryLabel(r.category)}</td>
                        <td className="px-2 py-2 font-mono text-xs">{r.expected}</td>
                        <td className="px-2 py-2 font-mono text-xs">{r.actual_status ?? "-"}</td>
                        <td className="px-2 py-2">
                          <StatusBadge tone={b.tone} label={b.label} />
                        </td>
                        <td className="px-4 py-2 text-right font-mono text-xs">{formatMs(r.latency_ms)}</td>
                      </tr>
                      {isOpen &&
                        r.steps.map((s) => {
                          const sb = verdictBadge(s.verdict);
                          return (
                            <tr
                              key={`step-${s.result_id}`}
                              className="cursor-pointer bg-subtle/60 text-xs hover:bg-subtle"
                              onClick={() => setOpen({ row: r, resultId: s.result_id })}
                            >
                              <td className="py-1.5 pl-12 pr-2">
                                Step {s.step_index + 1}
                                {s.verdict !== "PASS" && s.verdict_reason && (
                                  <span className="ml-2 text-error-fg">{s.verdict_reason}</span>
                                )}
                              </td>
                              <td className="px-2 py-1.5 font-mono">{s.operation}</td>
                              <td />
                              <td />
                              <td className="px-2 py-1.5 font-mono">{s.actual_status ?? "-"}</td>
                              <td className="px-2 py-1.5">
                                <StatusBadge tone={sb.tone} label={sb.label} />
                              </td>
                              <td className="px-4 py-1.5 text-right font-mono">{formatMs(s.latency_ms)}</td>
                            </tr>
                          );
                        })}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      )}

      {tab !== "results" && sideError && <Alert tone="error">{sideError}</Alert>}

      {tab === "log" && !sideError && (
        <div className="rounded-card border border-line bg-surface p-4">
          {log === null ? (
            <Spinner />
          ) : log.length === 0 ? (
            <p className="text-sm text-fg-muted">The log is empty.</p>
          ) : (
            <ol className="max-h-[600px] space-y-0.5 overflow-y-auto font-mono text-xs">
              {log.map((e, i) => (
                <li key={i} className="flex gap-3">
                  <span className="shrink-0 text-fg-muted">{e.ts}</span>
                  <span
                    className={`w-14 shrink-0 uppercase ${
                      e.level.toLowerCase() === "error" ? "text-error-fg" : e.level.toLowerCase().startsWith("warn") ? "text-warning-fg" : "text-fg-muted"
                    }`}
                  >
                    {e.level}
                  </span>
                  <span className="break-all">{e.message}</span>
                </li>
              ))}
            </ol>
          )}
        </div>
      )}

      {tab === "pool" && !sideError && (
        <div className="rounded-card border border-line bg-surface">
          {pool === null ? (
            <div className="p-4">
              <Spinner />
            </div>
          ) : pool.length === 0 ? (
            <p className="p-4 text-sm text-fg-muted">The resource pool is empty.</p>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="bg-subtle text-xs text-fg-2">
                <tr>
                  <th className="px-4 py-2 font-medium">Key</th>
                  <th className="px-2 py-2 font-medium">Value</th>
                  <th className="px-2 py-2 font-medium">Producer</th>
                  <th className="px-4 py-2 font-medium">Captured at</th>
                </tr>
              </thead>
              <tbody>
                {pool.map((p) => (
                  <tr key={p.key} className="border-t border-line">
                    <td className="px-4 py-2 font-mono text-xs">{p.key}</td>
                    <td className="px-2 py-2 font-mono text-xs">
                      {typeof p.value === "string" ? p.value : JSON.stringify(p.value)}
                      {p.secret && <span className="ml-2 rounded bg-subtle px-1.5 py-0.5 font-sans text-[10px] text-fg-2">masked</span>}
                    </td>
                    <td className="px-2 py-2 font-mono text-xs">{p.producer_operation ?? "-"}</td>
                    <td className="px-4 py-2 font-mono text-xs">{p.captured_at ?? "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {open && (
        <EvidenceDrawer sessionId={session.id} row={open.row} initialResultId={open.resultId} onClose={() => setOpen(null)} />
      )}
    </div>
  );
}
