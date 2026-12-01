"use client";

import { useMission } from "@/components/mission-provider";
import { CommandPalette } from "@/components/shell/command-palette";
import { usd } from "@/lib/format";
import { cn } from "@/lib/utils";

function ModeBadge() {
  const { health, offline } = useMission();
  const state = offline
    ? { label: "API OFFLINE", tone: "text-signal border-signal/40", dot: "bg-signal" }
    : !health
      ? { label: "CONNECTING", tone: "text-muted-foreground", dot: "bg-muted-foreground" }
      : health.mode === "live"
        ? { label: "LIVE", tone: "text-pass border-pass/40", dot: "bg-pass" }
        : { label: "MOCK", tone: "text-live border-live/40", dot: "bg-live" };

  return (
    <span
      role="status"
      title={health?.mode === "live" ? `${health.model} / ${health.fast_model}` : "Scripted decisions, real tools"}
      className={cn("flex items-center gap-2 rounded-full border px-3 py-1 font-mono text-xs", state.tone)}
    >
      <span className="relative flex size-2" aria-hidden>
        <span className={cn("absolute inset-0 animate-ping rounded-full opacity-70", state.dot)} />
        <span className={cn("relative size-2 rounded-full", state.dot)} />
      </span>
      {state.label}
    </span>
  );
}

export function TopBar() {
  const { metrics } = useMission();

  return (
    <header className="sticky top-0 z-20 border-b bg-night/70 backdrop-blur-xl">
      <div className="mx-auto flex max-w-[100rem] flex-wrap items-center gap-3 px-4 py-3 md:px-8">
        <p className="mr-auto font-heading text-base font-semibold tracking-tight">
          Sensia <span className="text-muted-foreground">Mission Control</span>
        </p>
        <ModeBadge />
        <dl className="hidden gap-5 font-mono text-xs sm:flex">
          <div className="flex gap-2">
            <dt className="text-muted-foreground">runs today</dt>
            <dd>{metrics?.runs_today ?? "-"}</dd>
          </div>
          <div className="flex gap-2">
            <dt className="text-muted-foreground">est. cost today</dt>
            <dd>{metrics ? usd(metrics.est_cost_today_usd) : "-"}</dd>
          </div>
        </dl>
        <CommandPalette />
      </div>
    </header>
  );
}
