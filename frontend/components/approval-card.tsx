"use client";

import { motion } from "framer-motion";
import { Check, Lock, Pencil, X } from "lucide-react";
import { useState, type KeyboardEvent } from "react";
import { toast } from "sonner";

import { Preview } from "@/components/approvals/previews";
import { useMission } from "@/components/mission-provider";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import type { Approval } from "@/lib/types";
import { cn } from "@/lib/utils";

const ANIMATION_MS = 900;

function ReviewBadges({ approval }: { approval: Approval }) {
  const review = approval.review;
  if (!review) return <span className="text-[11px] text-muted-foreground">not reviewed</span>;
  const failed = review.verdict === "fail";
  const risk = review.risk_score;
  return (
    <>
      <span className={cn("rounded-full border px-2 py-0.5 font-mono text-[11px] uppercase",
        failed ? "border-signal/50 text-signal" : "border-pass/50 text-pass")}>
        review {review.verdict}
      </span>
      <span className={cn("rounded-full px-2 py-0.5 font-mono text-[11px]",
        risk >= 50 ? "bg-signal text-white" : risk >= 30 ? "bg-amber-400/20 text-amber-300" : "bg-white/10")}>
        risk {risk}
      </span>
      {review.edited_by && (
        <span className="text-[11px] text-amber-300">edited by {review.edited_by} after review</span>
      )}
    </>
  );
}

/** A pending action: preview, optional edit, approve or reject. */
export function ApprovalCard({ approval, approver }: { approval: Approval; approver: string }) {
  const { refresh } = useMission();
  const [busy, setBusy] = useState(false);
  const [approved, setApproved] = useState(false);
  const [draft, setDraft] = useState<string | null>(null); // null = not editing
  const failed = approval.review?.verdict === "fail";
  const original = String(approval.args.body ?? "");
  const edited = draft !== null && draft !== original;

  async function decide(decision: "approve" | "reject") {
    if (busy) return;
    if (approver.trim().length < 2) return void toast.error("Enter your name as approver first.");
    if (draft !== null && !draft.trim()) return void toast.error("The email body cannot be empty.");
    setBusy(true);
    try {
      const body = decision === "approve" && edited ? draft : undefined;
      const result = await api.decide(approval.id, decision, approver.trim(), body);
      if (result.status === "failed") toast.error("Approved, but the action failed.");
      else if (decision === "approve") {
        setApproved(true);
        await new Promise((resolve) => setTimeout(resolve, ANIMATION_MS));
      } else toast.success("Rejected. Nothing was written.");
    } catch (error) {
      toast.error(errorMessage(error)); // includes "already decided"
    }
    await refresh();
    setBusy(false);
  }

  /** A approves, R rejects, only while the card has focus and nobody is typing. */
  function onKeyDown(event: KeyboardEvent) {
    const target = event.target as HTMLElement;
    if (target.matches("input, textarea, select")) return;
    if (event.ctrlKey || event.metaKey || event.altKey || event.repeat) return;
    const key = event.key.toLowerCase();
    if (key !== "a" && key !== "r") return;
    event.preventDefault();
    void decide(key === "a" ? "approve" : "reject");
  }

  const editor = draft !== null && (
    <textarea
      value={draft}
      onChange={(event) => setDraft(event.target.value)}
      aria-label="Email body"
      dir="auto"
      rows={Math.min(16, draft.split("\n").length + 3)}
      className="block w-full resize-y bg-white px-4 py-4 text-sm leading-relaxed text-[#1c1f26]"
    />
  );

  return (
    <motion.article
      layout
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      tabIndex={0}
      onKeyDown={onKeyDown}
      aria-label={`${approval.tool}, risk ${approval.review?.risk_score ?? "unknown"}. Press A to approve or R to reject.`}
      aria-busy={busy}
      className={cn("glass relative min-w-0 p-4 focus:!border-live/70", failed && "!border-signal/60")}
    >
      <header className="mb-3 flex flex-wrap items-center gap-2">
        <h2 className="mr-auto font-mono text-sm">{approval.tool}</h2>
        <ReviewBadges approval={approval} />
      </header>
      {failed && <p className="mb-3 text-sm text-signal">{approval.review?.issues.join(" ")}</p>}
      <Preview approval={approval} emailBody={editor || undefined} />
      <footer className="mt-4 flex flex-wrap items-center gap-2">
        <Button size="sm" disabled={busy} onClick={() => decide("approve")} className="bg-pass text-night hover:bg-pass/85">
          <Check aria-hidden /> {edited ? "Approve edited" : "Approve"} <kbd className="font-mono text-[10px] opacity-70">A</kbd>
        </Button>
        <Button size="sm" variant="outline" disabled={busy} onClick={() => decide("reject")}
          className="border-signal/50 text-signal hover:text-signal">
          <X aria-hidden /> Reject <kbd className="font-mono text-[10px] opacity-70">R</kbd>
        </Button>
        {approval.tool === "send_email" && (
          <Button size="sm" variant="ghost" disabled={busy} onClick={() => setDraft(draft === null ? original : null)}>
            <Pencil aria-hidden /> {draft === null ? "Edit" : "Discard edit"}
          </Button>
        )}
      </footer>
      {approved && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          className="absolute inset-0 grid place-items-center rounded-2xl bg-night/70 backdrop-blur-sm"
          role="status"
        >
          <motion.div initial={{ scale: 0.5 }} animate={{ scale: 1 }} transition={{ type: "spring", stiffness: 260, damping: 16 }}
            className="flex flex-col items-center gap-2 text-pass">
            <span className="grid size-16 place-items-center rounded-full border-2 border-pass shadow-[0_0_40px_rgb(52_211_153/0.5)]">
              <Check className="size-8" aria-hidden />
            </span>
            <span className="font-heading font-semibold">Approved and executed</span>
          </motion.div>
        </motion.div>
      )}
    </motion.article>
  );
}

/** A decided action. No controls: the decision cannot be changed. */
export function DecidedCard({ approval }: { approval: Approval }) {
  const result = String(approval.result?.status ?? "");
  const skipped = result.startsWith("skipped");
  const tone = approval.status === "executed" ? "text-pass" : "text-signal";

  return (
    <motion.article layout initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="glass min-w-0 p-4">
      <header className="flex flex-wrap items-center gap-2">
        <Lock className="size-3.5 text-muted-foreground" aria-label="Locked: the decision is final" />
        <h3 className="mr-auto font-mono text-sm">{approval.tool}</h3>
        <span className={cn("rounded-full border px-2 py-0.5 font-mono text-[11px] uppercase", tone)}>{approval.status}</span>
        {skipped && (
          <span className="rounded-full border border-amber-300/60 bg-amber-300/10 px-2 py-0.5 font-mono text-[11px] text-amber-300">
            idempotent skip
          </span>
        )}
      </header>
      <p className="mt-1 font-mono text-xs text-muted-foreground">
        {result ? `Result: ${result}` : approval.status === "rejected" ? "Rejected: nothing was written." : ""}
        {approval.result?.error ? ` ${String(approval.result.error)}` : ""}
      </p>
      <details className="mt-2 text-xs">
        <summary className="cursor-pointer text-muted-foreground">Show content</summary>
        <div className="mt-2">
          <Preview approval={approval} />
        </div>
      </details>
    </motion.article>
  );
}
