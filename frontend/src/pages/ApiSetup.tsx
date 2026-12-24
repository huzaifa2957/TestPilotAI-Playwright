import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { getAuth, getExplorer, getProject, listSessions, listSpecs, setAuth, setEnvironment } from "../api/endpoints";
import type { AuthConfigOut, ExplorerOut, ProjectDetailOut, SessionListItemOut } from "../api/types";
import { useSetBreadcrumb } from "../components/AppLayout";
import PageHeader from "../components/PageHeader";
import { Alert, Button, Card, StatusBadge, TextField, Toast } from "../components/ui";
import { formatDateTime } from "../lib/format";
import { sessionStatusBadge } from "../lib/labels";
import AuthForm, { buildAuthBody, draftFrom } from "./setup/AuthForm";
import type { AuthDraft } from "./setup/AuthForm";
import Explorer from "./setup/Explorer";
import SpecUpload, { activeFromHistory } from "./setup/SpecUpload";
import type { ActiveSpec } from "./setup/SpecUpload";

type EnvErrors = { environment_name?: string; base_url?: string };

/** M07 API Setup (FR4.1-FR4.5): specification, environment, authentication, then the explorer. */
export default function ApiSetup() {
  const projectId = Number(useParams().id);
  const setCrumbs = useSetBreadcrumb();

  const [project, setProject] = useState<ProjectDetailOut | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [activeSpec, setActiveSpec] = useState<ActiveSpec | null>(null);

  const [envName, setEnvName] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [envErrors, setEnvErrors] = useState<EnvErrors>({});

  const [savedAuth, setSavedAuth] = useState<AuthConfigOut | null>(null);
  const [draft, setDraft] = useState<AuthDraft>(draftFrom(null));
  const [authErrors, setAuthErrors] = useState<Record<string, string>>({});

  const [explorer, setExplorer] = useState<ExplorerOut | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const explorerRef = useRef<HTMLDivElement>(null);
  const hideToast = useCallback(() => setSaved(false), []);
  const [latest, setLatest] = useState<SessionListItemOut | null | undefined>(undefined);

  useEffect(() => {
    let cancelled = false;
    setLatest(undefined);
    listSessions(projectId)
      .then((rows) => !cancelled && setLatest(rows.reduce<SessionListItemOut | null>((a, r) => (!a || r.id > a.id ? r : a), null)))
      .catch(() => !cancelled && setLatest(null));
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  useEffect(() => {
    let cancelled = false;
    setExplorer(null);
    Promise.all([getProject(projectId), getAuth(projectId), listSpecs(projectId)])
      .then(([p, auth, specs]) => {
        if (cancelled) return;
        setProject(p);
        setEnvName(p.environment_name ?? "");
        setBaseUrl(p.base_url ?? "");
        setSavedAuth(auth);
        setDraft(draftFrom(auth));
        setActiveSpec(activeFromHistory(specs));
      })
      .catch((err: Error) => !cancelled && setLoadError(err instanceof ApiError && err.status === 404 ? "Project not found" : err.message));
    return () => {
      cancelled = true;
    };
  }, [projectId]);

  useEffect(() => {
    setCrumbs(project ? [project.name, "API Setup"] : ["API Setup"]);
  }, [project, setCrumbs]);

  function validateEnv(): EnvErrors {
    const errs: EnvErrors = {};
    if (!envName.trim()) errs.environment_name = "Environment name is required";
    if (!baseUrl.trim()) errs.base_url = "Base URL is required";
    else if (!/^https?:\/\/[^\s/]+/i.test(baseUrl.trim())) errs.base_url = "Enter an absolute http:// or https:// URL";
    return errs;
  }

  /** Save environment (+ auth if changed), then open the explorer (FR4.3, FR4.4, FR4.5). */
  async function saveAndExplore() {
    setSaveError(null);
    setSaved(false);
    const envErrs = validateEnv();
    let authBody;
    let authErrs: Record<string, string> = {};
    if (draft.dirty) ({ body: authBody, errors: authErrs } = buildAuthBody(draft));
    setEnvErrors(envErrs);
    setAuthErrors(authErrs);
    if (Object.keys(envErrs).length || Object.keys(authErrs).length) return;
    if (!activeSpec) {
      setSaveError("Upload a valid specification before exploring.");
      return;
    }

    setSaving(true);
    try {
      try {
        setProject(await setEnvironment(projectId, envName.trim(), baseUrl.trim()));
      } catch (err) {
        if (err instanceof ApiError && err.status === 422) {
          const errs: EnvErrors = {};
          for (const item of err.validationItems) {
            const field = item.loc[item.loc.length - 1] as keyof EnvErrors;
            errs[field] = item.msg.replace(/^Value error, /, "");
          }
          setEnvErrors(errs);
          return;
        }
        throw err;
      }
      if (authBody) {
        const masked = await setAuth(projectId, authBody);
        setSavedAuth(masked);
        setDraft(draftFrom(masked)); // drops every plaintext secret from state
      }
      setExplorer(await getExplorer(projectId));
      setSaved(true);
      requestAnimationFrame(() => explorerRef.current?.scrollIntoView({ behavior: "smooth" }));
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  if (loadError) return <Alert tone="error">{loadError}</Alert>;

  return (
    <div>
      <PageHeader
        title="API Setup"
        description="Upload the API specification, set the target environment and its authentication."
        mockupId="M07"
        action={
          <Button variant="primary" onClick={saveAndExplore} disabled={saving || !project}>
            {saving ? "Saving…" : "Save and explore"}
          </Button>
        }
      />
      <div className="space-y-4">
        {saveError && <Alert tone="error">{saveError}</Alert>}
        {saved && <Toast message="Settings saved." onDone={hideToast} />}
        {latest !== undefined && (
          <div className="flex flex-wrap items-center gap-3 rounded-card border border-line bg-surface px-5 py-3 text-sm">
            <span className="font-medium">Latest session</span>
            {latest ? (
              <>
                <span className="font-mono">#{latest.id}</span>
                <StatusBadge {...sessionStatusBadge(latest.status)} />
                <span className="text-fg-2">
                  {formatDateTime(latest.created_at)} · {latest.totals.passed} passed / {latest.totals.failed} failed /{" "}
                  {latest.totals.no_response} no response of {latest.totals.total}
                </span>
                <Link className="ml-auto font-medium text-teal underline underline-offset-2" to={`/sessions/${latest.id}/results`}>
                  View results
                </Link>
              </>
            ) : (
              <>
                <span className="text-fg-muted">No sessions yet.</span>
                <Link className="ml-auto font-medium text-teal underline underline-offset-2" to={`/projects/${projectId}/dependencies`}>
                  Open the dependency map
                </Link>
              </>
            )}
          </div>
        )}
        <SpecUpload
          projectId={projectId}
          active={activeSpec}
          onUploaded={(spec) => {
            setActiveSpec(spec);
            setExplorer(null);
          }}
        />
        <div className="grid grid-cols-2 items-start gap-4">
          <Card title="Environment">
            <div className="space-y-4">
              <TextField
                label="Environment name"
                placeholder="local"
                maxLength={50}
                value={envName}
                onChange={(e) => setEnvName(e.target.value)}
                errors={envErrors.environment_name}
              />
              <TextField
                label="Base URL"
                mono
                placeholder="http://localhost:8001"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                errors={envErrors.base_url}
              />
            </div>
          </Card>
          <AuthForm saved={savedAuth} draft={draft} errors={authErrors} onChange={setDraft} />
        </div>
        <div ref={explorerRef} className="pt-2">
          {explorer && <Explorer data={explorer} />}
        </div>
      </div>
    </div>
  );
}
