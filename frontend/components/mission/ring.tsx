"use client";

import { motion, useReducedMotion } from "framer-motion";

import { CountUp } from "@/components/mission/count-up";

/** A circular gauge from 0 to 100. A null value shows "n/a", never an invented number. */
export function Ring({ value, color, name, size = 84 }: { value: number | null; color: string; name: string; size?: number }) {
  const reduce = useReducedMotion();
  const radius = 42;
  const length = 2 * Math.PI * radius;

  return (
    <div
      role="img"
      aria-label={`${name}: ${value === null ? "not available" : `${value} out of 100`}`}
      className="relative"
      style={{ width: size, height: size }}
    >
      <svg viewBox="0 0 100 100" className="-rotate-90">
        <circle cx="50" cy="50" r={radius} fill="none" stroke="rgb(255 255 255 / 0.08)" strokeWidth="8" />
        {value !== null && (
          <motion.circle
            cx="50"
            cy="50"
            r={radius}
            fill="none"
            stroke={color}
            strokeWidth="8"
            strokeLinecap="round"
            strokeDasharray={length}
            initial={{ strokeDashoffset: length }}
            animate={{ strokeDashoffset: length * (1 - value / 100) }}
            transition={{ duration: reduce ? 0 : 1.2, ease: "easeOut" }}
          />
        )}
      </svg>
      <span className="absolute inset-0 grid place-items-center font-heading text-xl font-semibold tabular-nums" aria-hidden>
        {value === null ? (
          <span className="text-sm text-muted-foreground">n/a</span>
        ) : (
          <CountUp value={value} format={(n) => String(Math.round(n))} />
        )}
      </span>
    </div>
  );
}
