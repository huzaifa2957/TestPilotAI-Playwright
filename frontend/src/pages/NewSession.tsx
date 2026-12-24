import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { createSession, getExplorer, getProject, getSequences, runSession } from "../api/endpoints";
import type { CallSequenceOut, ExplorerOperation, SessionCreate, TestCategory } from "../api/types";
import { useProjectNav, useSetBreadcrumb } from "../components/AppLayout";
import PageHeader from "../components/PageHeader";
import { Alert, Button, Card, MethodBadge, Spinner } from "../components/ui";
import { CATEGORIES, categoryLabel, reasonText } from "../lib/labels";

type ScopeKind = "operations" | "sequence";

/** M10 New Test Session (FR6.1, FR6.3, FR6.4 schema rules + LLM-assisted, FR6.7 authorization). */
export default function NewSession() {
  const projectId = Number(useParams().id);
  const navigate = useNavigate();
  const setCrumbs = useSetBreadcrumb();
  const { refreshSessions } = useProjectNav();

  const [operations, setOperations] = useState<ExplorerOperation[] | null>(null);
  const [sequences, setSequences] = useState<CallSequenceOut[]>([]);
  const [loadError, setLoadError] = useState<{ message: string; noSpec: boolean } | null>(null);

  const [scopeKind, setScopeKind] = useState<ScopeKind>("operations");
  const [selectedOps, setSelectedOps] = useState<Set<string>>(new Set());
  const [sequenceId, setSequenceId] = useState("");
  const [categories, setCategories] = useState<Set<TestCategory>>(new Set(CATEGORIES));
  const [authorized, setAuthorized] = useState(false);
  const [schemaRules, setSchemaRules] = useState(true);
  const [llm, setLlm] = useState(false);

  const [running, setRunning] = useState(false);
  const [reasons, setReasons] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [createdId, setCreatedId] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    getProject(projectId)
      .then((p) => !cancelled && setCrumbs([p.name, "New Test Session"]))
      .catch(() => !cancelled && setCrumbs(["New Test Session"]));
    Promise.all([getExplorer(projectId), getSequences(projectId)])
      .then(([ex, seq]) => {
        if (cancelled) return;
        setOperations(ex.operations);
        setSelectedOps(new Set(ex.operations.map((o) => o.key)));
        setSequences(seq.sequences);
        setSequenceId(seq.sequences[0]?.id ?? "");
      })
      .catch((err: Error) => {
        if (cancelled) return;
        const noSpec = err instanceof ApiError && err.status === 409;
        setLoadError({ message: noSpec ? "This project has no valid specification yet." : err.message, noSpec });
      });
    return () => {
      cancelled = true;
    };
  }, [projectId, setCrumbs]);

  const scopeOk = scopeKind === "operations" ? selectedOps.size > 0 : sequenceId !== "";
  const strategyOk = schemaRules || llm; // FR6.4: at least one generation strategy
  const canStart = authorized && scopeOk && categories.size > 0 && strategyOk && !running;

  const toggle = <T,>(set: Set<T>, value: T): Set<T> => {
    const next = new Set(set);
    if (next.has(value)) next.delete(value);
    else next.add(value);
    return next;
  };

  async function start() {
    if (!canStart) return; // FR6.7 / CON-8: never start without the confirmation
    setRunning(true);
    setReasons([]);
    setError(null);
    setCreatedId(null);
    const body: SessionCreate = {
      scope: scopeKind === "operations" ? { operation_keys: [...selectedOps] } : { sequence_id: sequenceId },
      categories: CATEGORIES.filter((c) => categories.has(c)),
      strategies: { schema_rules: schemaRules, llm },
      authorization_confirmed: authorized,
    };
    let sessionId: number | null = null;
    try {
      const created = await createSession(projectId, body);
      sessionId = created.session_id;
      setCreatedId(sessionId);
      refreshSessions();
      await runSession(sessionId);
      refreshSessions();
      navigate(`/sessions/${sessionId}/results`);
    } catch (err) {
      if (err instanceof ApiError && err.ruleReasons.length) setReasons(err.ruleReasons);
      else setError(err instanceof Error ? err.message : String(err));
      setRunning(false);
    }
  }

  const header = (
    <PageHeader
      title="New Test Session"
      description="Choose what to test and which categories to generate, confirm authorization, then run."
      mockupId="M10"
      action={
        <Button variant="primary" onClick={start} disabled={!canStart} title={authorized ? undefined : "Tick the authorization checkbox first"}>
          {running ? "Running…" : "Start"}
        </Button>
      }
    />
  );

  if (loadError) {
    return (
      <div>
        {header}
        <Alert tone={loadError.noSpec ? "warning" : "error"}>
          {loadError.message}{" "}
          {loadError.noSpec && (
            <Link className="font-medium text-teal underline underline-offset-2" to={`/projects/${projectId}/setup`}>
              Upload a specification in API Setup
            </Link>
          )}
        </Alert>
      </div>
    );
  }

  if (!operations) {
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
      <div className="space-y-4">
        {running && (
          <Alert tone="warning">
            <Spinner label="Generating and running tests… this can take a moment for a large API." />
          </Alert>
        )}
        {reasons.length > 0 && (
          <Alert tone="error">
            <p className="font-medium">The session cannot start:</p>
            <ul className="mt-1 list-disc pl-5">
              {reasons.map((r) => (
                <li key={r}>{reasonText(r)}</li>
              ))}
            </ul>
          </Alert>
        )}
        {error && (
          <Alert tone="error">
            {error}
            {createdId != null && (
              <>
                {" "}
                <Link className="font-medium text-teal underline underline-offset-2" to={`/sessions/${createdId}/results`}>
                  Open the session's results
                </Link>
              </>
            )}
          </Alert>
        )}

        <Card title="Scope">
          <div className="mb-3 flex gap-6 text-sm">
            <label className="flex items-center gap-2">
              <input type="radio" name="scope" checked={scopeKind === "operations"} onChange={() => setScopeKind("operations")} />
              Operations
            </label>
            <label className="flex items-center gap-2">
              <input
                type="radio"
                name="scope"
                checked={scopeKind === "sequence"}
                onChange={() => setScopeKind("sequence")}
                disabled={sequences.length === 0}
              />
              One call sequence
            </label>
          </div>
          {scopeKind === "operations" ? (
            <div>
              <div className="mb-2 flex items-center gap-3 text-xs text-fg-muted">
                <span>
                  {selectedOps.size} / {operations.length} selected
                </span>
                <button className="text-teal underline underline-offset-2" onClick={() => setSelectedOps(new Set(operations.map((o) => o.key)))}>
                  Select all
                </button>
                <button className="text-teal underline underline-offset-2" onClick={() => setSelectedOps(new Set())}>
                  Clear
                </button>
              </div>
              <ul className="grid max-h-72 grid-cols-2 gap-1 overflow-y-auto">
                {operations.map((o) => (
                  <li key={o.key}>
                    <label className="flex items-center gap-2 rounded px-2 py-1 hover:bg-subtle">
                      <input
                        type="checkbox"
                        checked={selectedOps.has(o.key)}
                        onChange={() => setSelectedOps((s) => toggle(s, o.key))}
                      />
                      <MethodBadge method={o.method} />
                      <span className="truncate font-mono text-xs">{o.path}</span>
                    </label>
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="space-y-2">
              <select
                className="w-full rounded-ctl border border-line-strong bg-surface px-3 py-2 text-sm"
                value={sequenceId}
                onChange={(e) => setSequenceId(e.target.value)}
                aria-label="Call sequence"
              >
                {sequences.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name} ({s.steps.length} steps)
                  </option>
                ))}
              </select>
              <ol className="space-y-0.5 font-mono text-xs text-fg-2">
                {sequences
                  .find((s) => s.id === sequenceId)
                  ?.steps.map((st, i) => (
                    <li key={`${st.operation}-${i}`}>
                      {i + 1}. {st.operation}
                    </li>
                  ))}
              </ol>
            </div>
          )}
        </Card>

        <div className="grid grid-cols-2 items-start gap-4">
          <Card title="Test categories">
            <div className="grid grid-cols-2 gap-2 text-sm">
              {CATEGORIES.map((c) => (
                <label key={c} className="flex items-center gap-2">
                  <input type="checkbox" checked={categories.has(c)} onChange={() => setCategories((s) => toggle(s, c))} />
                  {categoryLabel(c)}
                </label>
              ))}
            </div>
            {categories.size === 0 && <p className="mt-2 text-xs text-error-fg">Select at least one category.</p>}
          </Card>
          <Card title="Generation strategy">
            <div className="space-y-2 text-sm">
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={schemaRules} onChange={(e) => setSchemaRules(e.target.checked)} />
                Schema rules
              </label>
              <label className="flex items-start gap-2">
                <input type="checkbox" className="mt-0.5" checked={llm} onChange={(e) => setLlm(e.target.checked)} />
                <span>
                  LLM-assisted (Gemini)
                  <span className="block text-xs text-fg-muted">
                    Up to 5 extra positive/negative inputs per operation, validated against the schema. Needs
                    GEMINI_API_KEY on the server; if the LLM fails, the session continues with schema rules.
                  </span>
                </span>
              </label>
            </div>
            {!strategyOk && <p className="mt-2 text-xs text-error-fg">Select at least one generation strategy.</p>}
          </Card>
        </div>

        <Card title="Authorization">
          <label className="flex items-start gap-3 text-sm">
            <input
              type="checkbox"
              className="mt-0.5"
              checked={authorized}
              onChange={(e) => setAuthorized(e.target.checked)}
              required
              aria-required="true"
            />
            <span>
              I confirm that I own this API or am authorized to test it. <span className="text-error-fg">*</span>
              <span className="block text-xs text-fg-muted">
                Required. The confirmation is stored with your account and the time (FR6.7).
              </span>
            </span>
          </label>
        </Card>

        <div className="flex justify-end">
          <Button variant="primary" onClick={start} disabled={!canStart}>
            {running ? "Running…" : "Start"}
          </Button>
        </div>
      </div>
    </div>
  );
}
