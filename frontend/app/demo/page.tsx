"use client";

import { motion, useReducedMotion } from "framer-motion";
import { Rocket, ShieldAlert } from "lucide-react";
import Link from "next/link";

// Where each agent sits around the core, in percent of the stage.
const AGENTS = [
  { name: "Orchestrator", x: 50, y: 6 },
  { name: "Auditor", x: 12, y: 28 },
  { name: "Strategist", x: 88, y: 28 },
  { name: "Copywriter", x: 12, y: 70 },
  { name: "Analyst", x: 88, y: 70 },
  { name: "Reviewer", x: 50, y: 94 },
];

/** A 10-second intro: agents appear (1-4 s), the gate closes (4.5 s), the promise (6-8 s), start (9 s). */
export default function DemoPage() {
  const reduce = useReducedMotion();
  // With reduced motion everything is shown at once.
  const at = (seconds: number, duration = 0.6) =>
    reduce ? { duration: 0 } : { delay: seconds, duration, ease: "easeOut" as const };

  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-8 px-4 py-10 text-center">
      <div className="relative h-72 w-full max-w-xl sm:h-80" aria-hidden>
        <svg className="absolute inset-0 size-full" viewBox="0 0 100 100" preserveAspectRatio="none">
          {AGENTS.map((a, i) => (
            <motion.line
              key={a.name}
              x1="50" y1="50" x2={a.x} y2={a.y}
              stroke="#22d3ee" strokeOpacity="0.5" strokeWidth="1" vectorEffect="non-scaling-stroke"
              initial={{ pathLength: 0, opacity: 0 }}
              animate={{ pathLength: 1, opacity: 1 }}
              transition={at(1 + i * 0.45)}
            />
          ))}
        </svg>
        {AGENTS.map((a, i) => (
          <div key={a.name} className="absolute -translate-x-1/2 -translate-y-1/2" style={{ left: `${a.x}%`, top: `${a.y}%` }}>
            <motion.span
              initial={{ opacity: 0, scale: 0.6 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={at(1.2 + i * 0.45)}
              className="block rounded-xl border border-live/60 bg-[#0d0f15] px-3 py-1.5 font-mono text-xs shadow-[0_0_20px_rgb(34_211_238/0.35)]"
            >
              {a.name}
            </motion.span>
          </div>
        ))}
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2">
          <motion.div
            initial={{ opacity: 0, scale: 0, rotate: -90 }}
            animate={{ opacity: 1, scale: 1, rotate: 0 }}
            transition={at(4.5, 0.9)}
            className="alarm grid size-24 place-items-center border-2 border-signal bg-signal/20"
            style={{ clipPath: "polygon(25% 5%, 75% 5%, 100% 50%, 75% 95%, 25% 95%, 0 50%)" }}
          >
            <ShieldAlert className="size-9 text-signal" />
          </motion.div>
        </div>
      </div>

      <h1 className="text-3xl font-semibold sm:text-5xl">
        <motion.span className="block" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={at(6)}>
          Agents that do the work.
        </motion.span>
        <motion.span className="block text-signal" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={at(7.4)}>
          Humans who stay in control.
        </motion.span>
      </h1>

      <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={at(9, 1)}>
        <Link
          href="/"
          className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-signal to-[#ff5c3d] px-8 py-4 font-heading text-lg font-semibold text-white shadow-[0_0_40px_rgb(255_45_85/0.45)] focus:opacity-100"
        >
          <Rocket className="size-5" aria-hidden /> Start mission
        </Link>
      </motion.div>
      <p className="text-xs text-muted-foreground">
        <Link href="/" className="underline">Skip intro</Link> · Demo with invented data
      </p>
    </div>
  );
}
