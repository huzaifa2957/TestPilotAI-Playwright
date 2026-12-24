import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { createProject, listProjects } from "../api/endpoints";
import type { ProjectOut, ProjectStatus } from "../api/types";
import { useSetBreadcrumb } from "../components/AppLayout";
import PageHeader from "../components/PageHeader";
import { Alert, Button, Dialog, StatusBadge, TextField } from "../components/ui";
import type { BadgeTone } from "../components/ui";

const STATUS: Record<ProjectStatus, { tone: BadgeTone; label: string }> = {
  no_spec: { tone: "neutral", label: "No specification" },
  spec_valid: { tone: "success", label: "Spec valid" },
  tested: { tone: "success", label: "Tested" },
};

/** S02 New project dialog (FR3.2): a duplicate name is shown inline. */
function NewProjectDialog({ onClose, onCreated }: { onClose: () => void; onCreated: (p: ProjectOut) => void }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [nameError, setNameError] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    if (!name.trim()) {
      setNameError("Project name is required");
      return;
    }
    setNameError(null);
    setBusy(true);
    try {
      onCreated(await createProject(name.trim(), description.trim()));
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) setNameError(err.message);
      else setFormError(err instanceof Error ? err.message : "Could not create the project");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog title="New project" onClose={onClose}>
      <form className="space-y-4" onSubmit={onSubmit} noValidate>
        {formError && <Alert tone="error">{formError}</Alert>}
        <TextField label="Name" value={name} maxLength={100} autoFocus onChange={(e) => setName(e.target.value)} errors={nameError} />
        <div className="space-y-1">
          <label htmlFor="f-description" className="block text-sm font-medium text-fg-2">
            Description
          </label>
          <textarea
            id="f-description"
            rows={3}
            maxLength={500}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="w-full rounded-ctl border border-line-strong px-3 py-2 text-sm outline-none focus:border-teal-light/50 focus:ring-2 focus:ring-teal/25"
          />
        </div>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" disabled={busy}>
            {busy ? "Creating…" : "Create project"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** M05 Workspace (FR3.1, FR3.2): the signed-in user's projects. */
export default function Workspace() {
  const navigate = useNavigate();
  const setCrumbs = useSetBreadcrumb();
  const [projects, setProjects] = useState<ProjectOut[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);

  useEffect(() => setCrumbs([]), [setCrumbs]);

  const load = useCallback(() => {
    listProjects()
      .then(setProjects)
      .catch((err: Error) => setError(err.message));
  }, []);
  useEffect(load, [load]);

  return (
    <div>
      <PageHeader
        title="Workspace"
        description="Your API testing projects and how much of each API has been exercised."
        mockupId="M05"
        action={
          <Button variant="primary" onClick={() => setDialogOpen(true)}>
            + New project
          </Button>
        }
      />
      {error && <Alert tone="error">{error}</Alert>}
      <div className="overflow-hidden rounded-card border border-line bg-surface">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line bg-subtle text-xs uppercase tracking-wide text-fg-2">
            <tr>
              <th className="px-5 py-3 font-medium">Name</th>
              <th className="px-5 py-3 font-medium">Description</th>
              <th className="px-5 py-3 font-medium">Exercised operations</th>
              <th className="px-5 py-3 font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {projects === null && !error && (
              <tr>
                <td colSpan={4} className="px-5 py-8 text-center text-fg-muted">
                  Loading…
                </td>
              </tr>
            )}
            {projects?.length === 0 && (
              <tr>
                <td colSpan={4} className="px-5 py-10 text-center text-fg-muted">
                  No projects yet. Create one to upload an API specification.
                </td>
              </tr>
            )}
            {projects?.map((p) => (
              <tr
                key={p.id}
                tabIndex={0}
                onClick={() => navigate(`/projects/${p.id}/setup`)}
                onKeyDown={(e) => e.key === "Enter" && navigate(`/projects/${p.id}/setup`)}
                className="cursor-pointer border-b border-line last:border-0 hover:bg-subtle"
              >
                <td className="px-5 py-3 font-medium">{p.name}</td>
                <td className="max-w-md truncate px-5 py-3 text-fg-2">{p.description || "—"}</td>
                <td className="px-5 py-3 font-mono">
                  {p.exercised_operations.covered}/{p.exercised_operations.total}
                </td>
                <td className="px-5 py-3">
                  <StatusBadge {...STATUS[p.status]} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {dialogOpen && (
        <NewProjectDialog
          onClose={() => setDialogOpen(false)}
          onCreated={(p) => {
            setDialogOpen(false);
            navigate(`/projects/${p.id}/setup`);
          }}
        />
      )}
    </div>
  );
}
