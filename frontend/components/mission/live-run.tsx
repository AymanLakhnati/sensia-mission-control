"use client";

import { useEffect, useRef } from "react";

import { useMission } from "@/components/mission-provider";
import { useRunStream } from "@/hooks/use-run-stream";
import type { RunEvent } from "@/lib/types";
import { cn } from "@/lib/utils";

const text = (value: unknown) => (typeof value === "string" ? value : JSON.stringify(value));

/** One line of the trace. All values are rendered as text, never as HTML. */
function describe({ type, data }: RunEvent): { body: string; tone?: string } {
  switch (type) {
    case "run_started":
      return { body: `run started: ${text(data.title)} (${text(data.mode)})` };
    case "agent_started":
      return { body: text(data.task), tone: "text-live" };
    case "agent_thinking":
      return { body: text(data.delta), tone: "text-foreground/80" };
    case "tool_call":
      return { body: `call ${text(data.tool)}`, tone: "text-live" };
    case "tool_result": {
      const failed = (data.result as { ok?: boolean } | undefined)?.ok === false;
      return { body: `${text(data.tool)} ${failed ? "failed" : "returned"}`, tone: failed ? "text-signal" : undefined };
    }
    case "handoff":
      return { body: `handoff to ${text(data.to_agent)}`, tone: "text-live" };
    case "review_verdict": {
      const passed = data.verdict === "pass";
      const issues = (data.issues as string[]).join(" ");
      return { body: `${passed ? "PASS" : "FAIL"} ${text(data.tool)} · risk ${text(data.risk_score)} ${issues}`,
        tone: passed ? "text-pass" : "text-signal" };
    }
    case "queued_for_approval":
      return { body: `queued ${text(data.tool)} for human approval`, tone: "text-signal" };
    case "escalated":
      return { body: `ESCALATED: ${text(data.reason)}`, tone: "text-signal" };
    case "agent_finished":
      return { body: "done" };
    case "run_finished":
      return { body: `run ${text(data.status)}`, tone: data.status === "completed" ? "text-pass" : "text-signal" };
  }
}

export function LiveRun({ runId }: { runId: string | null }) {
  const latest = useMission().runs[0]?.id ?? null;
  const shown = runId ?? latest;
  const { events, status } = useRunStream(shown);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    box.current?.scrollTo({ top: box.current.scrollHeight });
  }, [events]);

  return (
    <section className="glass flex min-h-80 flex-col" aria-labelledby="live-run-title">
      <header className="flex items-center justify-between border-b px-4 py-3">
        <h2 id="live-run-title" className="text-sm font-semibold">
          {runId ? "Live run" : "Latest run"}
        </h2>
        <span
          role="status"
          className={cn("font-mono text-xs", status === "streaming" ? "text-live" : "text-muted-foreground",
            status === "error" && "text-signal")}
        >
          {status}
        </span>
      </header>
      <div ref={box} tabIndex={0} aria-label="Run trace" className="max-h-96 flex-1 overflow-y-auto p-4 font-mono text-xs">
        {events.length === 0 ? (
          <p className="text-muted-foreground">
            {shown ? "Waiting for events..." : "No runs yet. Press Ctrl K and choose “Run lead-hot”."}
          </p>
        ) : (
          <ol className="space-y-1.5">
            {events.map((event, index) => {
              const line = describe(event);
              return (
                <li key={index} className="grid grid-cols-[6.5rem_1fr] gap-3">
                  <span className="truncate text-muted-foreground">{event.agent}</span>
                  <span className={cn("break-words whitespace-pre-wrap", line.tone)}>{line.body}</span>
                </li>
              );
            })}
          </ol>
        )}
      </div>
    </section>
  );
}
