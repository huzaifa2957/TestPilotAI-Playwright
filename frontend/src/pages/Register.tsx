import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import { register } from "../api/endpoints";
import { Alert, Button, TextField } from "../components/ui";
import { emailError, passwordPolicy } from "../lib/validation";
import AuthCard from "./AuthCard";

type Field = "full_name" | "email" | "password" | "password_confirm";
type Errors = Partial<Record<Field, string[]>>;

/** Map a FastAPI 422 body to field errors; password-policy errors come from ctx.errors (FR2.2). */
function errorsFrom422(err: ApiError): Errors {
  const out: Errors = {};
  for (const item of err.validationItems) {
    if (item.type === "password_policy" && Array.isArray(item.ctx?.errors)) {
      const policy = item.ctx.errors as string[];
      const mismatch = policy.filter((m) => m === "Passwords do not match");
      const rest = policy.filter((m) => m !== "Passwords do not match");
      if (rest.length) out.password = rest;
      if (mismatch.length) out.password_confirm = mismatch;
      continue;
    }
    const field = item.loc[item.loc.length - 1] as Field;
    if (field === "email") out.email = ["Enter a valid email address"];
    else if (field === "full_name") out.full_name = ["Full name is required"];
    else (out[field] ??= []).push(item.msg);
  }
  return out;
}

/** M02 Create account (FR2.1, FR2.2). */
export default function Register() {
  const navigate = useNavigate();
  const [form, setForm] = useState<Record<Field, string>>({
    full_name: "",
    email: "",
    password: "",
    password_confirm: "",
  });
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const set = (field: Field) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setForm((f) => ({ ...f, [field]: e.target.value }));

  function validate(): Errors {
    const out: Errors = {};
    if (!form.full_name.trim()) out.full_name = ["Full name is required"];
    const em = emailError(form.email);
    if (em) out.email = [em];
    const policy = passwordPolicy(form.password, form.password_confirm);
    const rest = policy.filter((m) => m !== "Passwords do not match");
    if (rest.length) out.password = rest;
    if (policy.length !== rest.length) out.password_confirm = ["Passwords do not match"];
    return out;
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setFormError(null);
    const local = validate();
    setErrors(local);
    if (Object.keys(local).length) return;

    setBusy(true);
    try {
      await register({ ...form, full_name: form.full_name.trim(), email: form.email.trim() });
      navigate("/signin", { state: { registered: true } });
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setErrors({ email: ["Email already registered"] });
      } else if (err instanceof ApiError && err.status === 422) {
        setErrors(errorsFrom422(err));
      } else {
        setFormError(err instanceof Error ? err.message : "Registration failed");
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Create account" description="Register to start testing your APIs." mockupId="M02">
      <form className="space-y-4" onSubmit={onSubmit} noValidate>
        {formError && <Alert tone="error">{formError}</Alert>}
        <TextField label="Full name" autoComplete="name" value={form.full_name} onChange={set("full_name")} errors={errors.full_name} />
        <TextField label="Email" type="email" autoComplete="email" value={form.email} onChange={set("email")} errors={errors.email} />
        <TextField
          label="Password"
          type="password"
          autoComplete="new-password"
          value={form.password}
          onChange={set("password")}
          errors={errors.password}
        />
        <p className="-mt-2 text-xs text-fg-muted">At least 8 characters, with letters and numbers.</p>
        <TextField
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          value={form.password_confirm}
          onChange={set("password_confirm")}
          errors={errors.password_confirm}
        />
        <Button type="submit" variant="primary" className="w-full" disabled={busy}>
          {busy ? "Creating…" : "Create account"}
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-fg-2">
        Already registered?{" "}
        <Link to="/signin" className="font-medium text-teal underline-offset-2 hover:underline">
          Sign in
        </Link>
      </p>
    </AuthCard>
  );
}
