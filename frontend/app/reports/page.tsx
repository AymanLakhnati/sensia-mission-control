"use client";

import { Sparkles } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { useMission } from "@/components/mission-provider";
import { ConversionsChart, CpaChart, day, SessionsChart } from "@/components/reports/charts";
import { Button } from "@/components/ui/button";
import { useRunStream } from "@/hooks/use-run-stream";
import { api, errorMessage } from "@/lib/api";
import type { KpiReport } from "@/lib/types";

const CLIENT = "Atlas Home";

function Narrative() {
  const { health, refresh } = useMission();
  const [runId, setRunId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const { events, status } = useRunStream(runId);
  const text = events
    .filter((e) => e.type === "agent_thinking" && e.agent === "analyst")
    .map((e) => String(e.data.delta))
    .join("\n\n");
  const queued = events.some((e) => e.type === "queued_for_approval");
  const verdict = events.findLast((e) => e.type === "review_verdict")?.data.verdict;
  const busy = starting || status === "connecting" || status === "streaming";

  async function generate() {
    setStarting(true);
    try {
      setRunId((await api.createRun({ case_id: "report" })).run_id);
      void refresh();
    } catch (error) {
      toast.error(errorMessage(error));
    }
    setStarting(false);
  }

  return (
    <aside className="glass flex min-w-0 flex-col p-4 xl:sticky xl:top-20 xl:max-h-[calc(100vh-7rem)]">
      <Button onClick={generate} disabled={busy} className="bg-live text-night hover:bg-live/85">
        <Sparkles aria-hidden /> {busy ? "Writing…" : "Generate weekly report with AI"}
      </Button>
      {health?.mode === "mock" && (
        <p className="mt-2 text-[11px] text-muted-foreground">
          MOCK mode: the wording is scripted; every number is computed from the data.
        </p>
      )}
      <div className="mt-3 min-h-40 flex-1 overflow-y-auto text-sm leading-relaxed whitespace-pre-wrap" tabIndex={0} aria-live="polite">
        {text || <span className="text-muted-foreground">The analyst’s narrative will stream here.</span>}
        {status === "streaming" && text && <span className="caret" aria-hidden />}
      </div>
      {verdict !== undefined && <p className="mt-3 font-mono text-xs">Compliance review: {String(verdict)}</p>}
      {queued && (
        <Link href="/approvals" className="mt-2 rounded-lg border border-signal/50 px-3 py-2 text-center text-sm text-signal">
          Report is waiting for your approval →
        </Link>
      )}
    </aside>
  );
}

export default function ReportsPage() {
  const [report, setReport] = useState<KpiReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.kpis(CLIENT).then(setReport, (e) => setError(errorMessage(e)));
  }, []);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold md:text-3xl">Reports</h1>
        <p className="text-sm text-muted-foreground">
          {CLIENT}
          {report && ` · ${day(report.start)} to ${day(report.end)} · invented data`}
        </p>
      </div>
      {error && <p role="alert" className="glass !border-signal/50 p-4 text-sm">{error}</p>}
      {!report && !error && <p className="glass p-6 text-sm text-muted-foreground">Loading KPIs…</p>}
      {report && (
        <>
          <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6" aria-label="Return on ad spend">
            {[["All channels", report.totals] as const, ...Object.entries(report.channels)].map(([name, c]) => (
              <li key={name} className="glass p-4">
                <p className="text-xs text-muted-foreground">{name} ROAS</p>
                <p className="mt-2 font-heading text-2xl font-semibold">{c.roas === null ? "—" : `${c.roas}×`}</p>
                <p className="mt-1 text-[11px] text-muted-foreground">
                  {c.roas === null ? "No ad spend" : `AED ${Math.round(c.spend_aed).toLocaleString("en")} spend`}
                </p>
              </li>
            ))}
          </ul>
          <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_22rem]">
            <div className="min-w-0 space-y-4">
              <SessionsChart report={report} />
              <ConversionsChart report={report} />
              <CpaChart report={report} />
              <details className="glass p-4 text-xs">
                <summary className="cursor-pointer">Daily totals as a table</summary>
                <div className="mt-3 max-h-72 overflow-auto" tabIndex={0}>
                  <table className="w-full text-right font-mono">
                    <thead className="text-muted-foreground">
                      <tr>
                        <th className="text-left">Date</th>
                        <th>Sessions</th>
                        <th>Spend AED</th>
                        <th>Conversions</th>
                        <th>Revenue AED</th>
                      </tr>
                    </thead>
                    <tbody>
                      {report.daily.map((d) => (
                        <tr key={d.date}>
                          <td className="text-left">{day(d.date)}</td>
                          <td>{d.sessions.toLocaleString("en")}</td>
                          <td>{Math.round(d.spend_aed).toLocaleString("en")}</td>
                          <td>{d.conversions}</td>
                          <td>{Math.round(d.revenue_aed).toLocaleString("en")}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </details>
            </div>
            <Narrative />
          </div>
        </>
      )}
    </div>
  );
}
