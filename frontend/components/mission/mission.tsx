"use client";

import { useSearchParams } from "next/navigation";

import { useMission } from "@/components/mission-provider";
import { AuditResult } from "@/components/mission/audit-result";
import { LiveRun } from "@/components/mission/live-run";
import { MetricStrip } from "@/components/mission/metric-strip";
import { API_URL } from "@/lib/api";

export function Mission() {
  const params = useSearchParams();
  const audit = params.get("audit");
  const { metrics, offline } = useMission();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold md:text-3xl">Mission</h1>
        <p className="text-sm text-muted-foreground">
          Agents draft. People decide. Nothing is written without approval.
        </p>
      </div>
      {offline && (
        <p role="alert" className="glass !border-signal/50 p-4 text-sm">
          Cannot reach the API at {API_URL}. Start it with <code className="font-mono">make dev</code>; if port 8000
          is taken, use <code className="font-mono">make dev API_PORT=8010</code>.
        </p>
      )}
      <MetricStrip />
      {audit && <AuditResult url={audit} />}
      <LiveRun runId={params.get("run")} />
      {metrics && (
        <details className="text-xs text-muted-foreground">
          <summary className="cursor-pointer">How “hours saved” is estimated</summary>
          <ul className="mt-2 list-disc space-y-1 pl-5">
            {metrics.assumptions.map((assumption) => (
              <li key={assumption}>{assumption}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
