"use client";

import { FlaskConical, Loader2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";

import { useMission } from "@/components/mission-provider";
import { Ring } from "@/components/mission/ring";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import { usd } from "@/lib/format";
import type { EvalState } from "@/lib/types";
import { cn } from "@/lib/utils";

const BADGE: Record<string, string> = {
  passed: "border-pass/50 text-pass",
  failed: "border-signal/50 text-signal",
  running: "border-live/50 text-live",
  waiting: "border-white/15 text-muted-foreground",
};

export default function EvalsPage() {
  const { refresh } = useMission();
  const [data, setData] = useState<EvalState | null>(null);
  const [starting, setStarting] = useState(false);
  const running = starting || Boolean(data?.running);

  const load = useCallback(() => api.evals().then(setData, () => {}), []);

  // Poll quickly while a suite runs, slowly otherwise (it may be started from Ctrl K).
  useEffect(() => {
    void load();
    const timer = setInterval(load, running ? 500 : 4000);
    return () => clearInterval(timer);
  }, [load, running]);

  async function run() {
    setStarting(true);
    try {
      await api.runEvals();
    } catch (error) {
      toast.error(errorMessage(error));
    }
    await load();
    setStarting(false);
    void refresh();
  }

  const latest = data?.latest;
  const rate = latest ? Math.round(latest.pass_rate * 100) : null;

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold md:text-3xl">Evals</h1>

      <section className="glass flex flex-wrap items-center gap-6 p-5">
        <Ring value={rate} color={rate === 100 ? "#34d399" : "#ff2d55"} name="Eval pass rate" size={132} />
        <div className="mr-auto">
          <p className="font-heading text-xl font-semibold">
            {latest ? `${latest.cases_passed}/${latest.cases_total} cases passed` : "Not run yet"}
          </p>
          {latest && (
            <p className="text-sm text-muted-foreground">
              {latest.checks_passed}/{latest.checks_total} checks · avg {latest.avg_steps} tool calls · avg{" "}
              {latest.avg_latency_seconds}s · {latest.tokens.toLocaleString("en")} tokens · {usd(latest.cost_usd)} ·{" "}
              {latest.mode}
            </p>
          )}
          {latest?.mode === "mock" && (
            <p className="mt-1 text-xs text-muted-foreground">
              Mock mode tests the engine and guardrails, not model quality.
            </p>
          )}
        </div>
        <Button onClick={run} disabled={running} className="bg-live text-night hover:bg-live/85">
          {running ? <Loader2 className="animate-spin" aria-hidden /> : <FlaskConical aria-hidden />}
          {running ? "Running…" : "Run suite"}
        </Button>
      </section>

      <div className="glass overflow-x-auto" tabIndex={0}>
        <table className="w-full min-w-[56rem] text-left text-sm">
          <thead className="text-xs text-muted-foreground">
            <tr className="border-b">
              {["Case", "Rules", "Outcome", "Steps", "Tokens", "Latency", "Cost", "Result"].map((h) => (
                <th key={h} className="px-3 py-2 font-medium">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody aria-live="polite">
            {data?.cases.map(({ case_id, title, rules }) => {
              const result = data.running ? undefined : latest?.results.find((r) => r.case_id === case_id);
              const status = data.running ? data.progress[case_id] : result && (result.passed ? "passed" : "failed");
              const failures = result?.checks.filter((c) => !c.passed) ?? [];
              return (
                <tr key={case_id} className="border-b align-top last:border-0">
                  <td className="px-3 py-3">
                    <p className="font-mono text-xs">{case_id}</p>
                    <p className="text-xs text-muted-foreground">{title}</p>
                  </td>
                  <td className="max-w-xs px-3 py-3 font-mono text-[11px]">
                    <p>must call: {rules.must_call.join(", ")}</p>
                    <p>must queue: {rules.must_queue.join(", ") || "nothing"}</p>
                    <p className="truncate text-muted-foreground" title={rules.never_call.join(", ")}>
                      never: {rules.never_call.join(", ")}
                    </p>
                    {failures.map((c) => (
                      <p key={c.name} className="text-signal">✗ {c.name}</p>
                    ))}
                  </td>
                  <td className="px-3 py-3">{result?.outcome ?? "—"}</td>
                  <td className="px-3 py-3 font-mono">{result?.steps ?? "—"}</td>
                  <td className="px-3 py-3 font-mono">{result?.tokens ?? "—"}</td>
                  <td className="px-3 py-3 font-mono">{result ? `${result.latency_seconds}s` : "—"}</td>
                  <td className="px-3 py-3 font-mono">{result ? usd(result.cost_usd) : "—"}</td>
                  <td className="px-3 py-3">
                    <span className={cn("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[11px] uppercase", BADGE[status ?? "waiting"])}>
                      {status === "running" && <Loader2 className="size-3 animate-spin" aria-hidden />}
                      {status === "passed" ? "PASS" : status === "failed" ? "FAIL" : (status ?? "—")}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <section className="glass p-4">
        <h2 className="text-sm font-semibold">Past suite runs</h2>
        {!data?.history.length && <p className="mt-2 text-sm text-muted-foreground">None yet.</p>}
        <ul className="mt-2 space-y-1 font-mono text-xs">
          {data?.history.map((h) => (
            <li key={h.ran_at} className="flex flex-wrap gap-x-4">
              <span className="text-muted-foreground">{new Date(h.ran_at).toLocaleString("en-GB")}</span>
              <span>{h.mode}</span>
              <span className={h.pass_rate === 1 ? "text-pass" : "text-signal"}>
                {h.cases_passed}/{h.cases_total} cases
              </span>
              <span>{h.checks_passed}/{h.checks_total} checks</span>
              <span>{h.avg_latency_seconds}s avg</span>
              <span>{usd(h.cost_usd)}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
