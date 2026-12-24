// Typed wrappers around the real backend endpoints (no mock data).
import { apiFetch } from "./client";
import type {
  CoverageOut,
  DependencyDetailOut,
  DependencyGraphOut,
  LogEntryOut,
  ResourcePoolOut,
  ResultDetailOut,
  ResultRowOut,
  SequencesOut,
  SessionCreate,
  SessionCreatedOut,
  SessionDetailOut,
  SessionListItemOut,
  SessionRunOut,
  SessionSummaryOut,
  TestCategory,
  Verdict,
  AuthConfigIn,
  AuthConfigOut,
  ExplorerOut,
  ProjectDetailOut,
  ProjectOut,
  SpecHistoryOut,
  SpecUploadOut,
  TokenOut,
  UserOut,
} from "./types";

/** POST /api/auth/login (FR1.1, FR1.2). */
export const login = (email: string, password: string) =>
  apiFetch<TokenOut>("/api/auth/login", { json: { email, password } });

/** POST /api/auth/register (FR2.1, FR2.2). */
export const register = (body: {
  full_name: string;
  email: string;
  password: string;
  password_confirm: string;
}) => apiFetch<UserOut>("/api/auth/register", { json: body });

/** GET /api/auth/me. */
export const me = () => apiFetch<UserOut>("/api/auth/me");

/** GET /api/projects (FR3.1). */
export const listProjects = () => apiFetch<ProjectOut[]>("/api/projects");

/** POST /api/projects (FR3.2). */
export const createProject = (name: string, description: string) =>
  apiFetch<ProjectDetailOut>("/api/projects", { json: { name, description } });

/** GET /api/projects/{id}. */
export const getProject = (id: number) => apiFetch<ProjectDetailOut>(`/api/projects/${id}`);

/** PUT /api/projects/{id}/environment (FR4.3). */
export const setEnvironment = (id: number, environment_name: string, base_url: string) =>
  apiFetch<ProjectDetailOut>(`/api/projects/${id}/environment`, {
    method: "PUT",
    json: { environment_name, base_url },
  });

/** GET /api/projects/{id}/auth: masked values only (FR4.4, CON-9). */
export const getAuth = (id: number) => apiFetch<AuthConfigOut>(`/api/projects/${id}/auth`);

/** PUT /api/projects/{id}/auth: the response is masked (FR4.4). */
export const setAuth = (id: number, body: AuthConfigIn) =>
  apiFetch<AuthConfigOut>(`/api/projects/${id}/auth`, { method: "PUT", json: body });

/** POST /api/projects/{id}/specifications (FR4.1, FR4.2). */
export const uploadSpec = (id: number, file: File) => {
  const form = new FormData();
  form.append("file", file);
  return apiFetch<SpecUploadOut>(`/api/projects/${id}/specifications`, { form });
};

/** GET /api/projects/{id}/specifications (FR17.1 history). */
export const listSpecs = (id: number) =>
  apiFetch<SpecHistoryOut[]>(`/api/projects/${id}/specifications`);

/** GET /api/projects/{id}/explorer (FR4.5, M08). */
export const getExplorer = (id: number) => apiFetch<ExplorerOut>(`/api/projects/${id}/explorer`);


/** GET /api/projects/{id}/dependency-graph (FR5.1, FR17.2, M09). */
export const getDependencyGraph = (id: number) =>
  apiFetch<DependencyGraphOut>(`/api/projects/${id}/dependency-graph`);

/** GET /api/projects/{id}/dependencies/{depId}: binding detail (FR5.2). */
export const getDependency = (id: number, depId: number) =>
  apiFetch<DependencyDetailOut>(`/api/projects/${id}/dependencies/${depId}`);

/** GET /api/projects/{id}/sequences (FR5.3). */
export const getSequences = (id: number) => apiFetch<SequencesOut>(`/api/projects/${id}/sequences`);

/** POST /api/projects/{id}/sessions (FR6.1, FR6.4, FR6.7). */
export const createSession = (id: number, body: SessionCreate) =>
  apiFetch<SessionCreatedOut>(`/api/projects/${id}/sessions`, { json: body });

/** GET /api/projects/{id}/sessions. */
export const listSessions = (id: number) =>
  apiFetch<SessionListItemOut[]>(`/api/projects/${id}/sessions`);

/** GET /api/sessions/{sid}. */
export const getSession = (sid: number) => apiFetch<SessionDetailOut>(`/api/sessions/${sid}`);

/** POST /api/sessions/{sid}/run: synchronous generate + execute (FR6.3, FR7.1). */
export const runSession = (sid: number) =>
  apiFetch<SessionRunOut>(`/api/sessions/${sid}/run`, { method: "POST" });

/** GET /api/sessions/{sid}/summary (FR7.1). */
export const getSummary = (sid: number) => apiFetch<SessionSummaryOut>(`/api/sessions/${sid}/summary`);

/** GET /api/sessions/{sid}/results with optional verdict/category filters (FR7.2). */
export const listResults = (sid: number, filters: { verdict?: Verdict; category?: TestCategory } = {}) => {
  const q = new URLSearchParams();
  if (filters.verdict) q.set("verdict", filters.verdict);
  if (filters.category) q.set("category", filters.category);
  const qs = q.toString();
  return apiFetch<ResultRowOut[]>(`/api/sessions/${sid}/results${qs ? `?${qs}` : ""}`);
};

/** GET /api/sessions/{sid}/results/{rid}: masked evidence (FR7.3). */
export const getResult = (sid: number, rid: number) =>
  apiFetch<ResultDetailOut>(`/api/sessions/${sid}/results/${rid}`);

/** GET /api/sessions/{sid}/log (FR7.4). */
export const getLog = (sid: number) => apiFetch<LogEntryOut[]>(`/api/sessions/${sid}/log`);

/** GET /api/sessions/{sid}/resource-pool: masked snapshot (FR5.4). */
export const getResourcePool = (sid: number) =>
  apiFetch<ResourcePoolOut>(`/api/sessions/${sid}/resource-pool`);

/** GET /api/projects/{id}/coverage?session_id= (FR10.1, FR10.2, FR10.4). */
export const getCoverage = (id: number, sessionId?: number) =>
  apiFetch<CoverageOut>(`/api/projects/${id}/coverage${sessionId ? `?session_id=${sessionId}` : ""}`);
