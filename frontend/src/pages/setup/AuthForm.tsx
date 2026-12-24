import type { AuthConfigIn, AuthConfigOut, AuthLocation, AuthType } from "../../api/types";
import { Card, StatusBadge, TextField } from "../../components/ui";

/** Editable auth draft. Secret fields start empty and are cleared after every save. */
export interface AuthDraft {
  auth_type: AuthType;
  location: AuthLocation;
  param_name: string;
  token: string;
  value: string;
  username: string;
  password: string;
  dirty: boolean;
}

export function draftFrom(saved: AuthConfigOut | null): AuthDraft {
  return {
    auth_type: saved?.auth_type ?? "none",
    location: saved?.location ?? "header",
    param_name: saved?.param_name ?? "",
    token: "",
    value: "",
    username: "",
    password: "",
    dirty: false,
  };
}

/** Validate the draft and build the PUT body; returns field errors instead when incomplete. */
export function buildAuthBody(d: AuthDraft): { body?: AuthConfigIn; errors: Record<string, string> } {
  const errors: Record<string, string> = {};
  const need = (field: keyof AuthDraft, label: string) => {
    if (!String(d[field]).trim()) errors[field] = `${label} is required`;
  };
  switch (d.auth_type) {
    case "none":
      return { body: { auth_type: "none" }, errors };
    case "bearer":
      need("token", "Token");
      return Object.keys(errors).length ? { errors } : { body: { auth_type: "bearer", token: d.token }, errors };
    case "api_key":
      need("param_name", "Name");
      need("value", "API key");
      return Object.keys(errors).length
        ? { errors }
        : { body: { auth_type: "api_key", location: d.location, param_name: d.param_name.trim(), value: d.value }, errors };
    case "basic":
      need("username", "Username");
      need("password", "Password");
      return Object.keys(errors).length
        ? { errors }
        : { body: { auth_type: "basic", username: d.username, password: d.password }, errors };
  }
}

const TYPES: { value: AuthType; label: string }[] = [
  { value: "none", label: "None" },
  { value: "bearer", label: "Bearer token" },
  { value: "api_key", label: "API key" },
  { value: "basic", label: "Basic" },
];

const MASKED_LABEL: Record<string, string> = {
  token: "Token",
  value: "API key",
  username: "Username",
  password: "Password",
};

/** M07 (c) Target-API authentication (FR4.4). Saved secrets are only ever shown masked (CON-9). */
export default function AuthForm({
  saved,
  draft,
  errors,
  onChange,
}: {
  saved: AuthConfigOut | null;
  draft: AuthDraft;
  errors: Record<string, string>;
  onChange: (d: AuthDraft) => void;
}) {
  const set = <K extends keyof AuthDraft>(key: K, v: AuthDraft[K]) => onChange({ ...draft, [key]: v, dirty: true });
  const hasSaved = saved && saved.auth_type !== "none";
  const secretHint = hasSaved ? "Leave empty to keep the saved value" : undefined;

  return (
    <Card title="Authentication">
      {hasSaved && (
        <div className="mb-4 rounded-ctl border border-line bg-subtle px-3 py-2 text-sm">
          <div className="mb-1 flex items-center gap-2">
            <StatusBadge tone="success" label="Saved" />
            <span className="text-fg-2">{TYPES.find((t) => t.value === saved.auth_type)?.label}</span>
            {saved.auth_type === "api_key" && (
              <span className="font-mono text-xs text-fg-2">
                {saved.location}: {saved.param_name}
              </span>
            )}
          </div>
          <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-0.5">
            {Object.entries(saved.masked).map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-fg-muted">{MASKED_LABEL[k] ?? k}</dt>
                <dd className="font-mono">{v}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      <div className="space-y-4">
        <div className="space-y-1">
          <label htmlFor="f-auth-type" className="block text-sm font-medium text-fg-2">
            Type
          </label>
          <select
            id="f-auth-type"
            value={draft.auth_type}
            onChange={(e) => set("auth_type", e.target.value as AuthType)}
            className="w-full rounded-ctl border border-line-strong bg-surface px-3 py-2 text-sm outline-none focus:border-teal-light/50 focus:ring-2 focus:ring-teal/25"
          >
            {TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>
        </div>

        {draft.auth_type === "bearer" && (
          <TextField
            label="Token"
            type="password"
            autoComplete="off"
            mono
            placeholder={secretHint}
            value={draft.token}
            onChange={(e) => set("token", e.target.value)}
            errors={errors.token}
          />
        )}

        {draft.auth_type === "api_key" && (
          <>
            <div className="grid grid-cols-2 gap-4">
              <div className="space-y-1">
                <label htmlFor="f-auth-loc" className="block text-sm font-medium text-fg-2">
                  Send in
                </label>
                <select
                  id="f-auth-loc"
                  value={draft.location}
                  onChange={(e) => set("location", e.target.value as AuthLocation)}
                  className="w-full rounded-ctl border border-line-strong bg-surface px-3 py-2 text-sm"
                >
                  <option value="header">Header</option>
                  <option value="query">Query parameter</option>
                </select>
              </div>
              <TextField
                label="Name"
                mono
                placeholder={draft.location === "header" ? "X-API-Key" : "api_key"}
                value={draft.param_name}
                onChange={(e) => set("param_name", e.target.value)}
                errors={errors.param_name}
              />
            </div>
            <TextField
              label="API key"
              type="password"
              autoComplete="off"
              mono
              placeholder={secretHint}
              value={draft.value}
              onChange={(e) => set("value", e.target.value)}
              errors={errors.value}
            />
          </>
        )}

        {draft.auth_type === "basic" && (
          <div className="grid grid-cols-2 gap-4">
            <TextField
              label="Username"
              type="password"
              autoComplete="off"
              placeholder={secretHint}
              value={draft.username}
              onChange={(e) => set("username", e.target.value)}
              errors={errors.username}
            />
            <TextField
              label="Password"
              type="password"
              autoComplete="off"
              placeholder={secretHint}
              value={draft.password}
              onChange={(e) => set("password", e.target.value)}
              errors={errors.password}
            />
          </div>
        )}
        <p className="text-xs text-fg-muted">
          Credentials are encrypted on the server and only ever shown masked.
        </p>
      </div>
    </Card>
  );
}
