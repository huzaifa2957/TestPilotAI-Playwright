// Client-side checks that mirror the backend rules, so errors appear inline before submit.
// The backend stays authoritative.

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export const MIN_PASSWORD_LENGTH = 8;

/** FR1.1: a valid e-mail format. */
export function emailError(email: string): string | null {
  if (!email.trim()) return "Email is required";
  return EMAIL_RE.test(email.trim()) ? null : "Enter a valid email address";
}

/** FR1.1: a password of at least 8 characters. */
export function loginPasswordError(password: string): string | null {
  if (!password) return "Password is required";
  return password.length < MIN_PASSWORD_LENGTH
    ? `Password must be at least ${MIN_PASSWORD_LENGTH} characters long`
    : null;
}

/** FR2.2: mirror of app/auth/policy.py (same messages, same order). */
export function passwordPolicy(password: string, confirm: string): string[] {
  const errors: string[] = [];
  if (password.length < MIN_PASSWORD_LENGTH) errors.push("Password must be at least 8 characters long");
  if (!/\p{L}/u.test(password)) errors.push("Password must contain at least one letter");
  if (!/\p{Nd}/u.test(password)) errors.push("Password must contain at least one number");
  if (new TextEncoder().encode(password).length > 72) errors.push("Password must be at most 72 bytes long");
  if (password !== confirm) errors.push("Passwords do not match");
  return errors;
}
