"use client";

import {
  ArrowRight,
  Bot,
  Check,
  CheckCircle2,
  ChevronRight,
  Flag,
  Loader2,
  Play,
  ShieldAlert,
  Siren,
  Sparkles,
  Wrench,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useMemo, useRef, type ReactNode } from "react";

import type { StreamStatus } from "@/hooks/use-run-stream";
import { buildTimeline, label, type TimelineEntry } from "@/lib/run-state";
import type { RunEvent } from "@/lib/types";
import { cn } from "@/lib/utils";

const MAX_JSON = 4000;
const str = (value: unknown) => (typeof value === "string" ? value : JSON.stringify(value));

type Row = { icon: LucideIcon; tone: string; title: ReactNode; body?: ReactNode };

function describe({ type, agent, data }: RunEvent, typing: boolean): Row {
  const who = label(agent);
  switch (type) {
    case "run_started":
      return { icon: Play, tone: "text-live", title: "Run started", body: `${str(data.title)} (${str(data.mode)})` };
    case "agent_started":
      return { icon: Bot, tone: "text-live", title: who, body: str(data.task) };
    case "agent_thinking":
      return {
        icon: Sparkles,
        tone: "text-muted-foreground",
        title: who,
        body: (
          <>
            {str(data.delta)}
            {typing && <span className="caret" aria-hidden />}
          </>
        ),
      };
    case "handoff":
      return {
        icon: ArrowRight,
        tone: data.to_agent === "human" ? "text-signal" : "text-live",
        title: `${label(str(data.from_agent))} → ${label(str(data.to_agent))}`,
        body: str(data.note),
      };
    case "review_verdict": {
      const passed = data.verdict === "pass";
      return {
        icon: passed ? CheckCircle2 : XCircle,
        tone: passed ? "text-pass" : "text-signal",
        title: `${passed ? "Passed" : "Failed"}: ${str(data.tool)} · risk ${str(data.risk_score)}`,
        body: (data.issues as string[]).join(" "),
      };
    }
    case "queued_for_approval":
      return { icon: ShieldAlert, tone: "text-signal", title: `Queued for approval: ${str(data.tool)}` };
    case "escalated":
      return { icon: Siren, tone: "text-signal", title: "Escalated to a human", body: str(data.reason) };
    case "agent_finished":
      return { icon: Check, tone: "text-pass", title: `${who} finished` };
    case "run_finished":
      return {
        icon: Flag,
        tone: data.status === "completed" ? "text-pass" : "text-signal",
        title: `Run ${str(data.status)}`,
      };
    default: // tool calls and results are rendered as ToolRow
      return { icon: Wrench, tone: "", title: type };
  }
}

const pretty = (value: unknown) => {
  const text = JSON.stringify(value, null, 2) ?? "";
  return text.length > MAX_JSON ? `${text.slice(0, MAX_JSON)}\n… (truncated)` : text;
};

function ToolRow({ entry, running }: { entry: Extract<TimelineEntry, { kind: "tool" }>; running: boolean }) {
  const failed = (entry.result as { ok?: boolean } | undefined)?.ok === false;
  return (
    <details className="group min-w-0">
      <summary className="flex cursor-pointer list-none items-center gap-1.5 rounded">
        <ChevronRight className="size-3 transition-transform group-open:rotate-90" aria-hidden />
        <span className={cn("font-semibold", failed ? "text-signal" : "text-live")}>{entry.tool}</span>
        <span className="text-muted-foreground">{label(entry.agent)}</span>
        {entry.result === undefined && running && <Loader2 className="size-3 animate-spin text-live" aria-label="running" />}
        {failed && <span className="text-signal">failed</span>}
      </summary>
      {(["args", "result"] as const).map((part) => (
        <div key={part} className="mt-1.5">
          <p className="text-[10px] text-muted-foreground uppercase">{part}</p>
          <pre tabIndex={0} className="max-h-48 overflow-auto rounded-md bg-black/40 p-2 text-[10px] whitespace-pre-wrap">
            {entry[part] === undefined ? "…" : pretty(entry[part])}
          </pre>
        </div>
      ))}
    </details>
  );
}

export function TracePanel({ events, status }: { events: RunEvent[]; status: StreamStatus }) {
  const entries = useMemo(() => buildTimeline(events), [events]);
  const box = useRef<HTMLDivElement>(null);
  const follow = useRef(true); // stop auto-scrolling once the reader scrolls up

  useEffect(() => {
    if (follow.current) box.current?.scrollTo({ top: box.current.scrollHeight });
  }, [events]);

  // An agent's text is still being typed if nothing else from that agent follows it.
  const typing = (event: RunEvent) =>
    status === "streaming" && events.findLast((e) => e.agent === event.agent) === event;

  return (
    <section className="glass flex h-[600px] min-w-0 flex-col" aria-labelledby="trace-title">
      <header className="flex items-center justify-between border-b px-4 py-3">
        <h2 id="trace-title" className="text-sm font-semibold">
          Trace
        </h2>
        <span
          role="status"
          className={cn("font-mono text-xs text-muted-foreground", status === "streaming" && "text-live",
            status === "error" && "text-signal")}
        >
          {status}
        </span>
      </header>
      <div
        ref={box}
        tabIndex={0}
        aria-label="Run trace"
        onScroll={(e) => {
          const el = e.currentTarget;
          follow.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
        }}
        className="flex-1 overflow-y-auto p-4 font-mono text-[11px] leading-relaxed"
      >
        {entries.length === 0 && <p className="text-muted-foreground">Deploy agents to see their work here.</p>}
        <ol className="relative space-y-3">
          {entries.map((entry) => {
            const row = entry.kind === "event" ? describe(entry.event, typing(entry.event)) : null;
            const Icon = row?.icon ?? Wrench;
            return (
              <li key={entry.key} className="relative grid grid-cols-[1.25rem_1fr] gap-2">
                <span className="absolute top-5 -bottom-3 left-[0.59rem] w-px bg-white/10" aria-hidden />
                <span className="grid size-5 place-items-center rounded-full border bg-night">
                  <Icon className={cn("size-3", row?.tone ?? "text-live")} aria-hidden />
                </span>
                {entry.kind === "tool" ? (
                  <ToolRow entry={entry} running={status === "streaming"} />
                ) : (
                  <div className="min-w-0">
                    <p className={cn("font-semibold", row?.tone)}>{row?.title}</p>
                    {row?.body && <p className="break-words whitespace-pre-wrap text-foreground/80">{row.body}</p>}
                  </div>
                )}
              </li>
            );
          })}
        </ol>
      </div>
    </section>
  );
}
