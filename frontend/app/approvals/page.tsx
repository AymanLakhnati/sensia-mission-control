"use client";

import { useEffect, useState } from "react";

import { ApprovalCard } from "@/components/approval-card";
import { useMission } from "@/components/mission-provider";

const STORAGE_KEY = "approver";

export default function ApprovalsPage() {
  const { pending } = useMission();
  const [approver, setApprover] = useState("Demo approver");

  useEffect(() => {
    try {
      setApprover(localStorage.getItem(STORAGE_KEY) ?? "Demo approver");
    } catch {
      // Storage can be blocked; the default name still works.
    }
  }, []);

  function rename(name: string) {
    setApprover(name);
    try {
      localStorage.setItem(STORAGE_KEY, name);
    } catch {}
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="mr-auto">
          <h1 className="text-2xl font-semibold md:text-3xl">Approvals</h1>
          <p className="text-sm text-muted-foreground">
            Focus a card (click or Tab), then press A to approve or R to reject. Decisions are final.
          </p>
        </div>
        <label className="text-xs text-muted-foreground">
          Approver
          <input
            value={approver}
            onChange={(event) => rename(event.target.value)}
            className="mt-1 block rounded-md border border-input bg-white/5 px-3 py-1.5 text-sm text-foreground"
          />
        </label>
      </div>
      {pending.length === 0 ? (
        <p className="glass p-6 text-sm text-muted-foreground">Nothing is waiting for you.</p>
      ) : (
        pending.map((approval) => <ApprovalCard key={approval.id} approval={approval} approver={approver} />)
      )}
    </div>
  );
}
