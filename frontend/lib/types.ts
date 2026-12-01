/** Shapes returned by the FastAPI backend. */

export type Health = { mode: "mock" | "live"; model: string; fast_model: string };

export type RunStatus = "running" | "completed" | "escalated" | "failed" | "timeout";

export type Run = {
  id: string;
  goal: string;
  mode: "mock" | "live";
  status: RunStatus;
  category: string | null;
  created_at: string;
  finished_at: string | null;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
};

export type ApprovalStatus = "pending" | "approved" | "rejected" | "executed" | "failed";

export type Review = {
  verdict: "pass" | "fail";
  risk_score: number;
  issues: string[];
  edited_by?: string;
};

export type Approval = {
  id: string;
  run_id: string | null;
  tool: string;
  args: Record<string, unknown>;
  status: ApprovalStatus;
  result: Record<string, unknown> | null;
  review: Review | null;
  created_at: string;
};

export type Metrics = {
  runs: { total: number; by_status: Record<RunStatus, number> };
  runs_today: number;
  tool_calls: number;
  approvals: Record<ApprovalStatus, number>;
  escalations: number;
  eval_pass_rate: number | null;
  avg_latency_seconds: number | null;
  tokens: { input: number; output: number };
  est_cost_usd: number;
  est_cost_today_usd: number;
  est_hours_saved: number;
  assumptions: string[];
};

export const EVENT_TYPES = [
  "run_started",
  "agent_started",
  "agent_thinking",
  "tool_call",
  "tool_result",
  "handoff",
  "queued_for_approval",
  "review_verdict",
  "escalated",
  "agent_finished",
  "run_finished",
] as const;

export type RunEvent = {
  type: (typeof EVENT_TYPES)[number];
  run_id: string;
  agent: string;
  data: Record<string, unknown>;
};

export type EvalScoreboard = {
  cases_passed: number;
  cases_total: number;
  checks_passed: number;
  checks_total: number;
};

export type AuditIssue = { severity: "high" | "medium" | "low"; code: string; message: string };

export type WebsiteAudit =
  | {
      ok: true;
      final_url: string;
      issues: AuditIssue[];
      html: { platform: string | null; response_ms: number; favicon: string | null };
      pagespeed: {
        available: boolean;
        error?: string;
        scores?: Record<string, number | null>;
        vitals?: { lcp_ms: number | null; cls: number | null; tbt_ms: number | null };
      };
    }
  | { ok: false; error: string };

export type ScoreResult = {
  ok: boolean;
  score: number;
  breakdown: { criterion: string; points: number; max: number }[];
  label: string;
  stage: string | null;
};

export type DemoCase = {
  id: string;
  title: string;
  text: string;
  url: string | null;
  url_editable: boolean;
};
