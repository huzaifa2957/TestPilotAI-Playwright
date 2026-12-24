// TypeScript mirrors of the backend Pydantic schemas (app/schemas/*.py).

export interface TokenOut {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
}

export interface LockedOut {
  detail: "Account locked";
  locked_until: string;
}

export interface UserOut {
  id: number;
  full_name: string;
  email: string;
}

export type ProjectStatus = "no_spec" | "spec_valid" | "tested";

export interface ProjectOut {
  id: number;
  name: string;
  description: string;
  status: ProjectStatus;
  exercised_operations: { covered: number; total: number };
  created_at: string;
}

export type AuthType = "none" | "bearer" | "api_key" | "basic";
export type AuthLocation = "header" | "query";

export interface ProjectDetailOut extends ProjectOut {
  environment_name: string | null;
  base_url: string | null;
  auth_type: AuthType;
}

export type AuthConfigIn =
  | { auth_type: "none" }
  | { auth_type: "bearer"; token: string }
  | { auth_type: "api_key"; location: AuthLocation; param_name: string; value: string }
  | { auth_type: "basic"; username: string; password: string };

export interface AuthConfigOut {
  auth_type: AuthType;
  location: AuthLocation | null;
  param_name: string | null;
  masked: Record<string, string>;
}

export type SpecFormat = string;

export interface SpecUploadOut {
  specification_id: number;
  format: SpecFormat;
  paths_count: number;
  operations_count: number;
}

export interface IssueOut {
  message: string;
  location: string;
}

export interface SpecUploadErrorOut {
  errors: IssueOut[];
}

export interface SpecHistoryOut {
  id: number;
  filename: string;
  format: SpecFormat;
  is_valid: boolean;
  is_active: boolean;
  uploaded_at: string;
  paths_count: number;
  operations_count: number;
}

export interface ExplorerParameter {
  name: string;
  location: string;
  required: boolean;
  schema: Record<string, unknown> | null;
}

export interface ExplorerResponse {
  description: string;
  schema: Record<string, unknown> | null;
}

export interface ExplorerOperation {
  key: string;
  method: string;
  path: string;
  operation_id: string | null;
  summary: string | null;
  tags: string[];
  parameters: ExplorerParameter[];
  request_body_schema: Record<string, unknown> | null;
  responses: Record<string, ExplorerResponse>;
  security: Record<string, string[]>[];
}

export interface ExplorerOut {
  specification_id: number;
  format: SpecFormat;
  security_schemes: Record<string, Record<string, unknown>>;
  operations: ExplorerOperation[];
}

// ---- Prompt 14: dependency graph, sessions, results, coverage ----

export type DependencyKind = "data" | "auth";

export interface PortOut {
  field: string;
  location: string;
}

export interface GraphNodeOut {
  id: string;
  method: string;
  path: string;
  /** Prompt 23: the operation has a security requirement. */
  protected: boolean;
  /** Prompt 23: column index (longest path on primary edges); -1 = independent. */
  layer: number;
  inputs: PortOut[];
  outputs: string[];
}

/** Prompt 23: primary = used for call sequences (FR5.3); alternative = other inferred match. */
export type EdgeRole = "primary" | "alternative";

export interface GraphEdgeOut {
  id: number;
  source: string;
  target: string;
  kind: DependencyKind;
  confidence: number;
  role: EdgeRole;
  producer_field: string | null;
  consumer_field: string | null;
  consumer_location: string | null;
  reason: string | null;
}

export interface UnresolvedParameterOut {
  operation: string;
  parameter: string;
  location: string;
}

export interface DependencyGraphOut {
  specification_id: number;
  nodes: GraphNodeOut[];
  edges: GraphEdgeOut[];
  unresolved_parameters: UnresolvedParameterOut[];
}

export interface DependencyDetailOut {
  id: number;
  producer_operation: string;
  producer_field: string | null;
  consumer_operation: string;
  consumer_field: string | null;
  consumer_location: string | null;
  kind: DependencyKind;
  confidence: number;
  reason: string | null;
}

export interface SequenceBindingOut {
  consumer_location: string;
  consumer_field: string;
  source: string;
  producer_operation: string;
}

export interface SequenceStepOut {
  operation: string;
  bindings: SequenceBindingOut[];
}

export interface CallSequenceOut {
  id: string;
  kind: "operation" | "crud";
  name: string;
  target: string;
  steps: SequenceStepOut[];
}

export interface BrokenEdgeOut {
  source: string;
  target: string;
  confidence: number;
  dependency_ids: number[];
}

export interface SequencesOut {
  sequences: CallSequenceOut[];
  broken_edges: BrokenEdgeOut[];
}

export type TestCategory = "positive" | "negative" | "boundary" | "multi_step";
export type Verdict = "PASS" | "FAIL" | "NO_RESPONSE";
export type SessionStatus = "ready" | "running" | "completed" | "failed";

export interface SessionCreate {
  scope: { operation_keys: string[] } | { sequence_id: string };
  categories: TestCategory[];
  strategies: { schema_rules: boolean; llm?: boolean };
  authorization_confirmed: boolean;
  seed?: number;
}

export interface SessionCreatedOut {
  session_id: number;
  status: SessionStatus;
  authorization_confirmed_at: string;
}

export interface SessionSummaryOut {
  total: number;
  passed: number;
  failed: number;
  no_response: number;
  duration_ms: number | null;
  /** FR17.4: e.g. "LLM unavailable: generation continued with schema rules". */
  warnings?: string[];
}

export interface SessionRunOut extends SessionSummaryOut {
  session_id: number;
  status: SessionStatus;
}

export interface SessionListItemOut {
  id: number;
  status: SessionStatus;
  created_at: string;
  totals: SessionSummaryOut;
}

export interface SessionDetailOut {
  id: number;
  project_id: number;
  specification_id: number;
  status: SessionStatus;
  scope: Record<string, unknown>;
  categories: TestCategory[];
  strategies: string[];
  seed: number;
  authorization_confirmed: boolean;
  authorization_confirmed_by: number | null;
  authorization_confirmed_at: string | null;
  created_by: number | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  totals: SessionSummaryOut;
}

export interface StepRowOut {
  result_id: number;
  step_index: number;
  operation: string;
  actual_status: number | null;
  verdict: Verdict;
  verdict_reason: string | null;
  latency_ms: number | null;
}

export interface ResultRowOut {
  result_id: number | null;
  test_case_id: number;
  test_name: string;
  operation: string;
  category: TestCategory;
  expected: string;
  actual_status: number | null;
  verdict: Verdict;
  verdict_reason: string | null;
  latency_ms: number | null;
  steps: StepRowOut[];
}

export interface AssertionRow {
  assertion: string;
  expected: unknown;
  actual: unknown;
  passed: boolean;
  message: string;
}

export interface ResultDetailOut {
  result_id: number;
  test_case_id: number;
  test_name: string;
  operation: string;
  step_index: number;
  verdict: Verdict;
  verdict_reason: string | null;
  status_code: number | null;
  latency_ms: number | null;
  executed_at: string | null;
  request: { method?: string; url?: string; headers?: Record<string, string>; body?: unknown } & Record<string, unknown>;
  response: ({ status?: number; headers?: Record<string, string>; body?: unknown } & Record<string, unknown>) | null;
  assertions: AssertionRow[];
}

export interface LogEntryOut {
  ts: string;
  level: string;
  message: string;
}

export interface PoolEntryOut {
  key: string;
  value: unknown;
  secret: boolean;
  producer_operation: string | null;
  captured_at: string | null;
}

export interface ResourcePoolOut {
  entries: PoolEntryOut[];
}

export interface CoverageMetric {
  covered: number;
  total: number;
  percent: number;
}

export interface OperationCoverage {
  operation_key: string;
  exercised: boolean;
  partitions_covered: string[];
  partitions_total: number;
  observed_statuses: number[];
  documented_statuses: string[];
}

export interface CoverageOut {
  operation: CoverageMetric;
  path: CoverageMetric;
  parameter: CoverageMetric;
  value_partition: CoverageMetric;
  status_code: CoverageMetric;
  undocumented_observed: { operation_key: string; status_code: number }[];
  per_operation: OperationCoverage[];
  specification_id: number;
  session_ids: number[];
}
