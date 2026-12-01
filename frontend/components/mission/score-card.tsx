"use client";

import { motion, useReducedMotion } from "framer-motion";

import { Ring } from "@/components/mission/ring";
import type { ScoreResult } from "@/lib/types";

const RING = { hot: "#ff2d55", warm: "#fbbf24", nurture: "#22d3ee" } as Record<string, string>;

const sentence = (text: string) =>
  (text.charAt(0).toUpperCase() + text.slice(1)).replace(/\buae\b/i, "UAE").replace(/\beurope\b/, "Europe");

export function ScoreCard({ score, phases }: { score: ScoreResult; phases: string[] }) {
  const reduce = useReducedMotion();

  return (
    <motion.section initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} className="glass min-w-0 p-5">
      <header className="flex items-center gap-4">
        <Ring value={score.score} color={RING[score.label] ?? "#22d3ee"} name="Lead score" size={104} />
        <div>
          <h2 className="text-sm font-semibold">Lead score</h2>
          <p className="font-heading text-2xl font-semibold capitalize">{score.label}</p>
          <p className="text-xs text-muted-foreground">{score.stage ?? "Nurture email only, no deal"}</p>
        </div>
      </header>

      <ul className="mt-4 space-y-2.5">
        {score.breakdown.map((item, index) => (
          <li key={item.criterion}>
            <div className="flex justify-between gap-2 text-xs">
              <span>{sentence(item.criterion)}</span>
              <span className="font-mono text-muted-foreground">
                +{item.points} / {item.max}
              </span>
            </div>
            <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-white/[0.07]" aria-hidden>
              <motion.div
                className="h-full rounded-full bg-live"
                initial={{ width: 0 }}
                animate={{ width: `${(item.points / item.max) * 100}%` }}
                transition={{ duration: reduce ? 0 : 0.7, delay: reduce ? 0 : 0.2 + index * 0.1 }}
              />
            </div>
          </li>
        ))}
      </ul>

      <h3 className="mt-5 text-xs font-semibold text-muted-foreground">90-day plan</h3>
      {phases.length === 0 ? (
        <p className="mt-2 font-mono text-xs text-live">Strategist is writing the plan…</p>
      ) : (
        <ol className="relative mt-3 space-y-3">
          {phases.map((phase, index) => (
            <motion.li
              key={phase}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.2 + index * 0.2 }}
              className="grid grid-cols-[1.75rem_1fr] items-start gap-3 text-sm"
            >
              <span className="grid size-7 place-items-center rounded-full border border-live/60 font-mono text-xs text-live">
                {index + 1}
              </span>
              <span className="pt-0.5">{phase}</span>
            </motion.li>
          ))}
        </ol>
      )}
    </motion.section>
  );
}
