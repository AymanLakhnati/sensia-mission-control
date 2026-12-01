"use client";

import { useEffect, useState } from "react";

import { ApprovalCard, DecidedCard } from "@/components/approval-card";
import { useMission } from "@/components/mission-provider";
import { api } from "@/lib/api";
import type { Approval } from "@/lib/types";

const STORAGE_KEY = "approver";
const risk = (a: Approval) => a.review?.risk_score ?? 100; // unreviewed goes first

export default function ApprovalsPage() {
  const { pending } = useMission();
  const [decided, setDecided] = useState<Approval[]>([]);
  const [approver, setApprover] = useState("Demo approver");

  useEffect(() => {
    try {
      setApprover(localStorage.getItem(STORAGE_KEY) ?? "Demo approver");
    } catch {
      // Storage can be blocked; the default name still works.
    }
  }, []);

  // `pending` changes on every poll and after every decision, so this stays current.
  useEffect(() => {
    api.approvals().then(
      (all) =>
        setDecided(
          all
            .filter((a) => a.status !== "pending")
            .sort((a, b) => (b.decided_at ?? "").localeCompare(a.decided_at ?? ""))
            .slice(0, 30),
        ),
      () => {},
    );
  }, [pending]);

  function rename(name: string) {
    setApprover(name);
    try {
      localStorage.setItem(STORAGE_KEY, name);
    } catch {}
  }

  const queue = [...pending].sort((a, b) => risk(b) - risk(a));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="text-2xl font-semibold md:text-3xl">Approvals</h1>
          <p className="text-sm text-muted-foreground">
            Highest risk first. Focus a card (click or Tab), then A approves or R rejects. Decisions are final.
          </p>
        </div>
        <label className="text-xs text-muted-foreground">
          Approver
          <input value={approver} onChange={(event) => rename(event.target.value)}
            className="mt-1 block rounded-md border border-input bg-white/5 px-3 py-1.5 text-sm text-foreground" />
        </label>
      </div>
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <section aria-label="Waiting for approval" className="min-w-0 space-y-4">
          <h2 className="text-sm font-semibold text-signal">Waiting ({queue.length})</h2>
          {queue.length === 0 ? (
            <p className="glass p-6 text-sm text-muted-foreground">Nothing is waiting for you.</p>
          ) : (
            queue.map((a) => <ApprovalCard key={a.id} approval={a} approver={approver} />)
          )}
        </section>
        <section aria-label="Executed and decided" tabIndex={0}
          className="min-w-0 space-y-3 xl:sticky xl:top-20 xl:max-h-[calc(100vh-6rem)] xl:overflow-y-auto">
          <h2 className="text-sm font-semibold text-pass">Executed and decided ({decided.length})</h2>
          {decided.length === 0 ? (
            <p className="glass p-6 text-sm text-muted-foreground">No decisions yet.</p>
          ) : (
            decided.map((a) => <DecidedCard key={a.id} approval={a} />)
          )}
        </section>
      </div>
    </div>
  );
}
