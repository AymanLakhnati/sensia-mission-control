"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { useMission } from "@/components/mission-provider";
import { AgentGraph } from "@/components/mission/agent-graph";
import { AuditCard } from "@/components/mission/audit-card";
import { LaunchPanel } from "@/components/mission/launch-panel";
import { MetricStrip } from "@/components/mission/metric-strip";
import { ScoreCard } from "@/components/mission/score-card";
import { TracePanel } from "@/components/mission/trace-panel";
import { useRunStream } from "@/hooks/use-run-stream";
import { API_URL, api, errorMessage } from "@/lib/api";
import { auditFrom, deriveGraph, scoreFrom } from "@/lib/run-state";
import type { WebsiteAudit } from "@/lib/types";

/** The command palette's "Audit a website" action: an audit with no agents. */
function StandaloneAudit({ url }: { url: string }) {
  const [audit, setAudit] = useState<WebsiteAudit | null>(null);

  useEffect(() => {
    let stale = false;
    setAudit(null);
    api
      .auditWebsite(url)
      .catch((error): WebsiteAudit => ({ ok: false, error: errorMessage(error) }))
      .then((result) => !stale && setAudit(result));
    return () => {
      stale = true;
    };
  }, [url]);

  if (!audit) {
    return (
      <p role="status" className="glass p-4 font-mono text-xs break-all text-live">
        Auditing {url}… PageSpeed can take up to 45 s.
      </p>
    );
  }
  return <AuditCard audit={audit} />;
}

export function Mission() {
  const params = useSearchParams();
  const auditUrl = params.get("audit");
  const { metrics, offline, pending, runs } = useMission();
  const runId = params.get("run") ?? runs[0]?.id ?? null;

  // One stream feeds the graph, the trace and both cards.
  const { events, status } = useRunStream(runId);
  const graph = useMemo(() => deriveGraph(events), [events]);
  const audit = auditFrom(events);
  const lead = scoreFrom(events);
  const waiting = pending.filter((a) => a.run_id === runId).length;

  return (
    <div className="space-y-4">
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
      {auditUrl && <StandaloneAudit url={auditUrl} />}
      <div className="grid gap-4 lg:grid-cols-[17rem_minmax(0,1fr)] xl:grid-cols-[17rem_minmax(0,1fr)_21rem]">
        <LaunchPanel />
        <AgentGraph graph={graph} waiting={waiting} />
        <div className="min-w-0 lg:col-span-2 xl:col-span-1">
          <TracePanel events={events} status={status} />
        </div>
      </div>
      {(audit || lead) && (
        <div className="grid items-start gap-4 lg:grid-cols-2">
          {audit && <AuditCard key={`audit-${runId}`} audit={audit} />}
          {lead && <ScoreCard key={`score-${runId}`} score={lead.score} phases={lead.phases} />}
        </div>
      )}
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
