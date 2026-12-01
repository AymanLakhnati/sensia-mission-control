/** Typed client for the backend. Every request goes through `request`. */

import type {
  Approval,
  ApprovalStatus,
  AuditEntry,
  DemoCase,
  EvalScoreboard,
  EvalState,
  Health,
  KpiReport,
  Metrics,
  Run,
  WebsiteAudit,
} from "@/lib/types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    cache: "no-store",
    ...(body === undefined
      ? {}
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
  });
  if (!response.ok) {
    const detail = await response
      .json()
      .then((json: { detail?: unknown }) => (typeof json.detail === "string" ? json.detail : null))
      .catch(() => null);
    throw new ApiError(response.status, detail ?? `Request failed (${response.status})`);
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => request<Health>("/api/health"),
  metrics: () => request<Metrics>("/api/metrics"),
  runs: (limit = 20) => request<Run[]>(`/api/runs?limit=${limit}`),
  cases: () => request<{ disclaimer: string; cases: DemoCase[] }>("/api/cases"),
  createRun: (body: {
    case_id?: string;
    text?: string;
    url?: string;
    competitors?: string[];
    company?: string;
    sender_email?: string;
  }) =>
    request<{ run_id: string }>("/api/runs", body),
  streamUrl: (runId: string) => `${API_URL}/api/runs/${encodeURIComponent(runId)}/stream`,
  approvals: (status?: ApprovalStatus) =>
    request<Approval[]>(`/api/approvals${status ? `?status=${status}` : ""}`),
  decide: (id: string, decision: "approve" | "reject", approver: string, editedBody?: string) =>
    request<Approval>(`/api/approvals/${encodeURIComponent(id)}/decision`, {
      decision,
      approver,
      edited_body: editedBody,
    }),
  evals: () => request<EvalState>("/api/evals"),
  kpis: (client: string) => request<KpiReport>(`/api/kpis?client=${encodeURIComponent(client)}`),
  audit: (limit: number) => request<AuditEntry[]>(`/api/audit?limit=${limit}`),
  runEvals: () => request<EvalScoreboard>("/api/evals/run", {}),
  auditWebsite: (url: string) => request<WebsiteAudit>("/api/audit-website", { url }),
};

export const errorMessage = (error: unknown) =>
  error instanceof Error ? error.message : "Something went wrong";
