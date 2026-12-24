// Fetch wrapper for the TestPilot AI backend.
// - Base URL from VITE_API_URL (default http://localhost:8000).
// - Bearer token from an in-memory store mirrored to sessionStorage.
// - 401 (except on sign-in itself) clears the token and redirects to /signin.
// - Error messages come from the backend "detail" field.

export const API_URL: string = (import.meta.env.VITE_API_URL ?? "http://localhost:8000").replace(
  /\/+$/,
  "",
);

const TOKEN_KEY = "testpilot.token";
const LOGIN_PATH = "/api/auth/login";

let memoryToken: string | null = sessionStorage.getItem(TOKEN_KEY);

/** In-memory token store mirrored to sessionStorage (cleared when the tab closes). */
export const tokenStore = {
  get(): string | null {
    return memoryToken;
  },
  set(token: string): void {
    memoryToken = token;
    sessionStorage.setItem(TOKEN_KEY, token);
  },
  clear(): void {
    memoryToken = null;
    sessionStorage.removeItem(TOKEN_KEY);
  },
};

/** A FastAPI 422 validation error item. */
export interface ValidationItem {
  loc: (string | number)[];
  msg: string;
  type: string;
  ctx?: Record<string, unknown>;
}

/** Error thrown for any non-2xx response. */
export class ApiError extends Error {
  readonly status: number;
  readonly body: unknown;

  constructor(status: number, message: string, body: unknown) {
    super(message);
    this.status = status;
    this.body = body;
  }

  /** The 422 validation items, if the body has the FastAPI list shape. */
  get validationItems(): ValidationItem[] {
    const detail = (this.body as { detail?: unknown } | null)?.detail;
    return Array.isArray(detail) ? (detail as ValidationItem[]) : [];
  }

  /** Business-rule reason codes of a session 422/409 (`detail.reasons`). */
  get ruleReasons(): string[] {
    const detail = (this.body as { detail?: unknown } | null)?.detail;
    const reasons = (detail as { reasons?: unknown } | null)?.reasons;
    return Array.isArray(reasons) ? (reasons as string[]) : [];
  }
}

function messageFrom(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  const nested = (detail as { message?: unknown } | null)?.message;
  if (typeof nested === "string") return nested;
  if (Array.isArray(detail)) {
    return detail.map((d: ValidationItem) => d.msg).join("; ");
  }
  if (status === 0) return "Cannot reach the server";
  return `Request failed (${status})`;
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  json?: unknown;
  form?: FormData;
}

/** Call the backend and return the parsed JSON body (throws ApiError on failure). */
export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = tokenStore.get();
  if (token) headers.Authorization = `Bearer ${token}`;

  let body: BodyInit | undefined;
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.json);
  } else if (options.form) {
    body = options.form; // the browser sets the multipart boundary
  }

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method: options.method ?? (body ? "POST" : "GET"),
      headers,
      body,
    });
  } catch {
    throw new ApiError(0, "Cannot reach the server", null);
  }

  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }

  if (!response.ok) {
    if (response.status === 401 && path !== LOGIN_PATH) {
      tokenStore.clear();
      const here = window.location.pathname;
      // Public pages (landing M00, register) just reload signed out; app pages go to sign-in.
      if (here === "/" || here === "/register") window.location.reload();
      else if (here !== "/signin") window.location.assign("/signin");
    }
    throw new ApiError(response.status, messageFrom(response.status, data), data);
  }
  return data as T;
}
