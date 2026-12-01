"use client";

import { motion } from "framer-motion";
import { Check, X } from "lucide-react";
import { useState, type KeyboardEvent } from "react";
import { toast } from "sonner";

import { useMission } from "@/components/mission-provider";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import type { Approval } from "@/lib/types";
import { cn } from "@/lib/utils";

export function ApprovalCard({ approval, approver }: { approval: Approval; approver: string }) {
  const { refresh } = useMission();
  const [busy, setBusy] = useState(false);
  const review = approval.review;
  const failed = review?.verdict === "fail";

  async function decide(decision: "approve" | "reject") {
    if (busy) return;
    if (approver.trim().length < 2) {
      toast.error("Enter your name as approver first.");
      return;
    }
    setBusy(true);
    try {
      const result = await api.decide(approval.id, decision, approver.trim());
      if (result.status === "failed") toast.error("Approved, but the action failed.");
      else toast.success(`${approval.tool}: ${String(result.result?.status ?? result.status)}`);
    } catch (error) {
      toast.error(errorMessage(error)); // includes "already decided"
    }
    await refresh();
    setBusy(false);
  }

  /** A approves, R rejects, only while this card (or something in it) has focus. */
  function onKeyDown(event: KeyboardEvent) {
    // Ignore shortcuts like Ctrl+A, and a held-down key.
    if (event.ctrlKey || event.metaKey || event.altKey || event.repeat) return;
    const key = event.key.toLowerCase();
    if (key !== "a" && key !== "r") return;
    event.preventDefault();
    void decide(key === "a" ? "approve" : "reject");
  }

  return (
    <motion.article
      layout
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      tabIndex={0}
      onKeyDown={onKeyDown}
      onClick={(event) => event.currentTarget.focus()}
      aria-label={`${approval.tool}, ${review?.verdict ?? "not reviewed"}. Press A to approve or R to reject.`}
      aria-busy={busy}
      className={cn("glass p-4 focus:!border-live/70", failed && "!border-signal/60")}
    >
      <header className="flex flex-wrap items-center gap-2">
        <h2 className="mr-auto font-mono text-sm">{approval.tool}</h2>
        {review && (
          <>
            <span className={cn("rounded-full border px-2 py-0.5 font-mono text-[11px] uppercase",
              failed ? "border-signal/50 text-signal" : "border-pass/50 text-pass")}>
              review {review.verdict}
            </span>
            <span className="font-mono text-[11px] text-muted-foreground">risk {review.risk_score}/100</span>
          </>
        )}
      </header>
      {failed && <p className="mt-2 text-sm text-signal">{review.issues.join(" ")}</p>}
      <dl className="mt-3 space-y-2 text-sm">
        {Object.entries(approval.args).map(([name, value]) => (
          <div key={name} className="grid gap-1 sm:grid-cols-[9rem_1fr]">
            <dt className="font-mono text-xs text-muted-foreground">{name}</dt>
            <dd className="max-h-48 overflow-y-auto break-words whitespace-pre-wrap">{String(value)}</dd>
          </div>
        ))}
      </dl>
      <footer className="mt-4 flex flex-wrap items-center gap-2">
        <Button size="sm" disabled={busy} onClick={() => decide("approve")}
          className="bg-pass text-night hover:bg-pass/85">
          <Check aria-hidden /> Approve <kbd className="font-mono text-[10px] opacity-70">A</kbd>
        </Button>
        <Button size="sm" variant="outline" disabled={busy} onClick={() => decide("reject")}
          className="border-signal/50 text-signal hover:text-signal">
          <X aria-hidden /> Reject <kbd className="font-mono text-[10px] opacity-70">R</kbd>
        </Button>
      </footer>
    </motion.article>
  );
}
