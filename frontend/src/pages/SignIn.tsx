import { useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { ApiError } from "../api/client";
import type { LockedOut } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert, Button, TextField } from "../components/ui";
import { formatHHMM } from "../lib/format";
import { emailError, loginPasswordError } from "../lib/validation";
import AuthCard from "./AuthCard";

const GENERIC_ERROR = "Invalid email or password";

/** M01 Sign in (FR1.1, FR1.2). */
export default function SignIn() {
  const { token, signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const state = location.state as { from?: string; registered?: boolean } | null;

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fieldErrors, setFieldErrors] = useState<{ email?: string | null; password?: string | null }>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (token) return <Navigate to={state?.from ?? "/workspace"} replace />;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    const errs = { email: emailError(email), password: loginPasswordError(password) };
    setFieldErrors(errs);
    setFormError(null);
    if (errs.email || errs.password) return;

    setBusy(true);
    try {
      await signIn(email.trim(), password);
      navigate(state?.from ?? "/workspace", { replace: true });
    } catch (err) {
      if (err instanceof ApiError && err.status === 423) {
        const body = err.body as LockedOut;
        setFormError(`Account locked until ${formatHHMM(body.locked_until)}`);
      } else if (err instanceof ApiError && (err.status === 401 || err.status === 422)) {
        setFormError(GENERIC_ERROR);
      } else {
        setFormError(err instanceof Error ? err.message : "Sign in failed");
      }
    } finally {
      setPassword("");
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Sign in" description="Sign in to test your REST APIs." mockupId="M01">
      <form className="space-y-4" onSubmit={onSubmit} noValidate>
        {state?.registered && !formError && <Alert tone="success">Account created. You can sign in now.</Alert>}
        {formError && <Alert tone="error">{formError}</Alert>}
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          errors={fieldErrors.email}
        />
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          errors={fieldErrors.password}
        />
        <Button type="submit" variant="primary" className="w-full" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </Button>
      </form>
      <p className="mt-6 text-center text-sm text-fg-2">
        No account?{" "}
        <Link to="/register" className="font-medium text-teal underline-offset-2 hover:underline">
          Create account
        </Link>
      </p>
    </AuthCard>
  );
}
