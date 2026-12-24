import { useRef, useState } from "react";
import type { DragEvent } from "react";
import { ApiError } from "../../api/client";
import { uploadSpec } from "../../api/endpoints";
import type { IssueOut, SpecHistoryOut, SpecUploadErrorOut, SpecUploadOut } from "../../api/types";
import { Alert, Card, StatusBadge } from "../../components/ui";

const ACCEPT = [".yaml", ".yml", ".json"];

export interface ActiveSpec {
  filename: string;
  format: string;
  paths_count: number;
  operations_count: number;
}

export function activeFromHistory(history: SpecHistoryOut[]): ActiveSpec | null {
  const active = history.find((s) => s.is_active);
  return active ? { ...active } : null;
}

/** M07 (a) Specification upload (FR4.1, FR4.2): drop zone + file picker. */
export default function SpecUpload({
  projectId,
  active,
  onUploaded,
}: {
  projectId: number;
  active: ActiveSpec | null;
  onUploaded: (spec: ActiveSpec) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [issues, setIssues] = useState<{ filename: string; errors: IssueOut[] } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [justUploaded, setJustUploaded] = useState(false);

  async function handle(file: File | undefined) {
    if (!file) return;
    setIssues(null);
    setError(null);
    setJustUploaded(false);
    if (!ACCEPT.some((ext) => file.name.toLowerCase().endsWith(ext))) {
      setError(`Unsupported file type. Use ${ACCEPT.join(", ")}.`);
      return;
    }
    setBusy(true);
    try {
      const out: SpecUploadOut = await uploadSpec(projectId, file);
      onUploaded({ filename: file.name, ...out });
      setJustUploaded(true);
    } catch (err) {
      if (err instanceof ApiError && err.status === 422 && (err.body as SpecUploadErrorOut)?.errors) {
        setIssues({ filename: file.name, errors: (err.body as SpecUploadErrorOut).errors });
      } else {
        setError(err instanceof Error ? err.message : "Upload failed");
      }
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    void handle(e.dataTransfer.files[0]);
  }

  return (
    <Card title="Specification" aside={<span className="text-xs text-fg-muted">OpenAPI 3.x / Swagger 2.0</span>}>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        onClick={() => input.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => e.key === "Enter" && input.current?.click()}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-card border-2 border-dashed px-6 py-8 text-center transition ${
          dragging ? "border-teal-light/50 bg-teal/5" : "border-line-strong hover:border-line-strong"
        }`}
      >
        <p className="text-sm font-medium">{busy ? "Validating…" : "Drop a specification file here"}</p>
        <p className="mt-1 text-xs text-fg-muted">
          or <span className="text-teal underline underline-offset-2">choose a file</span> · <span className="font-mono">{ACCEPT.join(" ")}</span>
        </p>
        <input
          ref={input}
          type="file"
          accept={ACCEPT.join(",")}
          className="hidden"
          onChange={(e) => void handle(e.target.files?.[0])}
        />
      </div>

      <div className="mt-4 space-y-3">
        {error && <Alert tone="error">{error}</Alert>}
        {issues && (
          <div role="alert" className="rounded-ctl border border-error/30 bg-error-tint p-3">
            <div className="mb-2 flex items-center gap-2">
              <StatusBadge tone="error" label="Invalid" />
              <span className="font-mono text-xs text-error-fg">{issues.filename}</span>
              <span className="text-xs text-error-fg">
                {issues.errors.length} error{issues.errors.length === 1 ? "" : "s"}
              </span>
            </div>
            <ul className="space-y-1">
              {issues.errors.map((iss, i) => (
                <li key={i} className="text-sm text-error-fg">
                  <span className="font-mono text-xs">{iss.location}</span> · {iss.message}
                </li>
              ))}
            </ul>
          </div>
        )}
        {active ? (
          <div className="flex items-center gap-4 rounded-ctl border border-line bg-subtle px-3 py-2 text-sm">
            <StatusBadge tone="success" label={justUploaded ? "Uploaded and valid" : "Active spec"} />
            <span className="font-mono text-xs">{active.filename}</span>
            <span className="ml-auto flex gap-4 text-fg-2">
              <span>
                Format <span className="font-mono text-fg">{active.format}</span>
              </span>
              <span>
                Paths <span className="font-mono text-fg">{active.paths_count}</span>
              </span>
              <span>
                Operations <span className="font-mono text-fg">{active.operations_count}</span>
              </span>
            </span>
          </div>
        ) : (
          !issues && <p className="text-sm text-fg-muted">No valid specification uploaded yet.</p>
        )}
      </div>
    </Card>
  );
}
