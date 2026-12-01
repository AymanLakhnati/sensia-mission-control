"use client";

import { motion } from "framer-motion";
import { Activity, CheckCircle2, Clock, DollarSign, ShieldAlert, Timer, type LucideIcon } from "lucide-react";
import Link from "next/link";

import { useMission } from "@/components/mission-provider";
import { CountUp } from "@/components/mission/count-up";
import { percent, usd } from "@/lib/format";
import { cn } from "@/lib/utils";

type Metric = {
  label: string;
  value: number | null;
  format: (n: number) => string;
  hint: string;
  icon: LucideIcon;
  tone: string;
  href?: string;
  alarm?: boolean;
};

export function MetricStrip() {
  const { metrics: m } = useMission();
  const waiting = m?.approvals.pending ?? null;

  const items: Metric[] = [
    { label: "Hours saved (est.)", value: m?.est_hours_saved ?? null, format: (n) => n.toFixed(1),
      hint: "Estimate from stated assumptions", icon: Clock, tone: "text-pass" },
    { label: "Runs", value: m?.runs.total ?? null, format: (n) => String(Math.round(n)),
      hint: `${m?.tool_calls ?? 0} tool calls`, icon: Activity, tone: "text-live" },
    { label: "Waiting for you", value: waiting, format: (n) => String(Math.round(n)),
      hint: "Approval queue", icon: ShieldAlert, tone: "text-signal", href: "/approvals",
      alarm: (waiting ?? 0) > 0 },
    { label: "Eval pass rate", value: m?.eval_pass_rate ?? null, format: percent,
      hint: m?.eval_pass_rate == null ? "Not run yet: Ctrl K" : "Last eval run", icon: CheckCircle2,
      tone: "text-pass" },
    { label: "Avg latency", value: m?.avg_latency_seconds ?? null, format: (n) => `${n.toFixed(1)}s`,
      hint: "Per finished run", icon: Timer, tone: "text-live" },
    { label: "Est. cost", value: m?.est_cost_usd ?? null, format: usd,
      hint: m ? `${(m.tokens.input + m.tokens.output).toLocaleString("en")} tokens` : "", icon: DollarSign,
      tone: "text-foreground" },
  ];

  return (
    <ul className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
      {items.map((item, index) => {
        const card = (
          <div
            className={cn("glass h-full p-4", item.href && "transition-colors hover:bg-white/[0.06]",
              item.alarm && "alarm !border-signal/60")}
          >
            <div className="flex items-start justify-between gap-2">
              <p className="text-xs text-muted-foreground">{item.label}</p>
              <item.icon className={cn("size-4 shrink-0", item.tone)} aria-hidden />
            </div>
            <p className={cn("mt-3 font-heading text-3xl font-semibold tabular-nums", item.alarm && "text-signal")}>
              {item.value === null ? "—" : <CountUp value={item.value} format={item.format} />}
            </p>
            <p className="mt-1 text-[11px] text-muted-foreground">{item.hint}</p>
          </div>
        );
        return (
          <motion.li
            key={item.label}
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: index * 0.06 }}
          >
            {item.href ? (
              <Link href={item.href} className="block h-full rounded-2xl">
                {card}
              </Link>
            ) : (
              card
            )}
          </motion.li>
        );
      })}
    </ul>
  );
}
