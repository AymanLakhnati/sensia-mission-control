"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { toast } from "sonner";

import { api } from "@/lib/api";
import type { Approval, Health, Metrics, Run, RunStatus } from "@/lib/types";

const POLL_MS = 4000;

type Mission = {
  health: Health | null;
  metrics: Metrics | null;
  pending: Approval[];
  runs: Run[];
  offline: boolean;
  refresh: () => Promise<void>;
};

const MissionContext = createContext<Mission | null>(null);

export function useMission() {
  const mission = useContext(MissionContext);
  if (!mission) throw new Error("useMission must be used inside MissionProvider");
  return mission;
}

/** Polls the backend for everything the shell shows, and raises toasts for news. */
export function MissionProvider({ children }: { children: ReactNode }) {
  const [data, setData] = useState<Omit<Mission, "refresh">>({
    health: null,
    metrics: null,
    pending: [],
    runs: [],
    offline: false,
  });
  const router = useRouter();
  // What has already been seen; null until the first load, which stays quiet.
  const seen = useRef<{ approvals: Set<string>; runs: Map<string, RunStatus> } | null>(null);
  const inFlight = useRef<Promise<void> | null>(null);

  const load = useCallback(async () => {
    try {
      const [health, metrics, pending, runs] = await Promise.all([
        api.health(),
        api.metrics(),
        api.approvals("pending"),
        api.runs(20),
      ]);
      const before = seen.current;
      if (before && window.location.pathname !== "/demo") {
        const newApprovals = pending.filter((a) => !before.approvals.has(a.id));
        if (newApprovals.length) {
          toast.warning(`${newApprovals.length} action(s) waiting for approval`, {
            action: { label: "Review", onClick: () => router.push("/approvals") },
          });
        }
        runs
          .filter((r) => r.status !== "running" && (before.runs.get(r.id) ?? "running") === "running")
          .slice(0, 3)
          .forEach((r) => {
            const show = r.status === "completed" ? toast.success : toast.error;
            show(`Run ${r.status}`, { description: r.goal });
          });
      }
      seen.current = {
        approvals: new Set([...(before?.approvals ?? []), ...pending.map((a) => a.id)]),
        runs: new Map(runs.map((r) => [r.id, r.status])),
      };
      setData({ health, metrics, pending, runs, offline: false });
    } catch {
      setData((current) => ({ ...current, offline: true }));
    }
  }, [router]);

  // Never run two loads at once, so toasts cannot be raised twice.
  const refresh = useCallback(async () => {
    while (inFlight.current) await inFlight.current;
    inFlight.current = load().finally(() => (inFlight.current = null));
    await inFlight.current;
  }, [load]);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => {
      if (!document.hidden && !inFlight.current) void refresh();
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [refresh]);

  return <MissionContext.Provider value={{ ...data, refresh }}>{children}</MissionContext.Provider>;
}
