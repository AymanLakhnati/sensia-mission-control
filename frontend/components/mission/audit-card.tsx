"use client";

import { motion } from "framer-motion";
import { Globe } from "lucide-react";
import { useState } from "react";

import { Ring } from "@/components/mission/ring";
import type { WebsiteAudit } from "@/lib/types";
import { cn } from "@/lib/utils";

const GAUGES = [
  ["performance", "Performance"],
  ["seo", "SEO"],
  ["accessibility", "Accessibility"],
  ["best-practices", "Best Practices"],
] as const;

const PILL = {
  high: "border-signal/50 text-signal",
  medium: "border-amber-300/50 text-amber-300",
  low: "border-white/20 text-muted-foreground",
};

// Google's bands for Lighthouse scores.
const scoreColor = (score: number) => (score >= 90 ? "#34d399" : score >= 50 ? "#fbbf24" : "#ff2d55");

function Favicon({ src }: { src: string | null }) {
  const [broken, setBroken] = useState(false);
  // Only web addresses; the server has already checked this one is a real image.
  if (!src || broken || !/^https?:\/\//.test(src)) {
    return <Globe className="size-5 shrink-0 text-live" aria-hidden />;
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={src} alt="" referrerPolicy="no-referrer" onError={() => setBroken(true)} className="size-5 shrink-0 rounded" />
  );
}

function Vital({ name, value, good, show }: { name: string; value: number | null | undefined; good: number; show: (n: number) => string }) {
  const missing = value === null || value === undefined;
  return (
    <li
      className={cn("rounded-full border px-3 py-1 font-mono text-xs",
        missing ? "text-muted-foreground" : value <= good ? "border-pass/50 text-pass" : "border-signal/50 text-signal")}
    >
      {name} {missing ? "n/a" : `${show(value)} ${value <= good ? "good" : "slow"}`}
    </li>
  );
}

export function AuditCard({ audit }: { audit: WebsiteAudit }) {
  if (!audit.ok) {
    return (
      <section className="glass !border-signal/50 p-4">
        <h2 className="text-sm font-semibold">Website audit failed</h2>
        <p className="mt-2 text-sm text-signal">{audit.error}</p>
      </section>
    );
  }
  const { pagespeed, html } = audit;
  const vitals = pagespeed.vitals;

  return (
    <motion.section initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} className="glass min-w-0 p-5">
      <header className="flex flex-wrap items-center gap-3">
        <Favicon src={html.favicon} />
        <div className="mr-auto min-w-0">
          <h2 className="text-sm font-semibold">Website audit</h2>
          <p className="font-mono text-xs break-all text-muted-foreground">{audit.final_url}</p>
        </div>
        <span className="rounded-full border border-live/40 px-2.5 py-0.5 text-xs text-live">
          {html.platform ?? "Platform not detected"}
        </span>
        <span className="font-mono text-xs text-muted-foreground">{html.response_ms} ms</span>
      </header>

      <ul className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {GAUGES.map(([key, name]) => {
          const score = pagespeed.scores?.[key] ?? null;
          return (
            <li key={key} className="flex flex-col items-center gap-1">
              <Ring value={score} color={scoreColor(score ?? 0)} name={name} />
              <span className="text-xs text-muted-foreground">{name}</span>
            </li>
          );
        })}
      </ul>
      {!pagespeed.available && (
        <p className="mt-2 text-center text-xs text-amber-300">
          {pagespeed.error ?? "PageSpeed unavailable"}: no scores. The issues below come from the real HTML audit.
        </p>
      )}

      <ul className="mt-4 flex flex-wrap gap-2" aria-label="Core Web Vitals">
        <Vital name="LCP" value={vitals?.lcp_ms} good={2500} show={(n) => `${(n / 1000).toFixed(1)}s`} />
        <Vital name="CLS" value={vitals?.cls} good={0.1} show={(n) => n.toFixed(2)} />
        <Vital name="TBT" value={vitals?.tbt_ms} good={200} show={(n) => `${n}ms`} />
      </ul>

      <h3 className="mt-5 text-xs font-semibold text-muted-foreground">
        Top issues ({Math.min(5, audit.issues.length)} of {audit.issues.length})
      </h3>
      <ol className="mt-2 space-y-2">
        {audit.issues.slice(0, 5).map((issue, index) => (
          <motion.li
            key={issue.message}
            initial={{ opacity: 0, x: -10 }}
            animate={{ opacity: 1, x: 0 }}
            transition={{ delay: 0.15 + index * 0.08 }}
            className="flex items-start gap-3 text-sm"
          >
            <span className={cn("w-16 shrink-0 rounded-full border text-center font-mono text-[10px] uppercase", PILL[issue.severity])}>
              {issue.severity}
            </span>
            <span>{issue.message}</span>
          </motion.li>
        ))}
      </ol>
    </motion.section>
  );
}
