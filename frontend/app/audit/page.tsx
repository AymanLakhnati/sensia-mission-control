"use client";

import { RefreshCw } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";
import type { AuditEntry } from "@/lib/types";
import { cn } from "@/lib/utils";

const LIMIT = 5000;
const ROW = 34; // fixed row height in px, which makes virtualisation simple
const HEIGHT = 480;
const OVERSCAN = 8;

const tone = (action: string) =>
  action.startsWith("approval") || action.startsWith("proposal")
    ? "text-signal"
    : action.startsWith("tool") || action.startsWith("event.tool")
      ? "text-live"
      : "text-foreground";

export default function AuditPage() {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [actor, setActor] = useState("");
  const [kind, setKind] = useState("");
  const [scrollTop, setScrollTop] = useState(0);
  const [selected, setSelected] = useState<AuditEntry | null>(null);

  const load = useCallback(() => {
    api.audit(LIMIT).then(
      (rows) => {
        setEntries(rows);
        setError(null);
      },
      (e) => setError(errorMessage(e)),
    );
  }, []);
  useEffect(load, [load]);

  // Build the searchable text once, not on every keystroke.
  const indexed = useMemo(
    () => entries.map((e) => ({ e, haystack: `${e.actor} ${e.action} ${e.run_id ?? ""} ${JSON.stringify(e.detail)}`.toLowerCase() })),
    [entries],
  );
  const actors = useMemo(() => [...new Set(entries.map((e) => e.actor))].sort(), [entries]);
  const kinds = useMemo(() => [...new Set(entries.map((e) => e.action.split(".")[0]))].sort(), [entries]);
  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return indexed
      .filter(({ e, haystack }) =>
        (!actor || e.actor === actor) && (!kind || e.action.startsWith(`${kind}.`)) && haystack.includes(needle))
      .map(({ e }) => e);
  }, [indexed, query, actor, kind]);

  // Only the rows in view (plus a margin) are in the DOM.
  const first = Math.max(0, Math.min(Math.floor(scrollTop / ROW), rows.length - 1) - OVERSCAN);
  const visible = rows.slice(first, first + Math.ceil(HEIGHT / ROW) + 2 * OVERSCAN);
  const field = "rounded-md border border-input bg-[#11131a] px-3 py-1.5 text-sm";

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold md:text-3xl">Audit log</h1>
      <p className="text-sm text-muted-foreground">Append-only: the database rejects updates and deletes.</p>
      <div className="flex flex-wrap gap-2">
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search…"
          aria-label="Search the audit log" className={cn(field, "min-w-40 flex-1")} />
        <select aria-label="Actor" value={actor} onChange={(e) => setActor(e.target.value)} className={field}>
          <option value="">All actors</option>
          {actors.map((a) => <option key={a}>{a}</option>)}
        </select>
        <select aria-label="Event type" value={kind} onChange={(e) => setKind(e.target.value)} className={field}>
          <option value="">All types</option>
          {kinds.map((k) => <option key={k}>{k}</option>)}
        </select>
        <Button variant="outline" size="sm" onClick={load}>
          <RefreshCw aria-hidden /> Refresh
        </Button>
      </div>
      {error && <p role="alert" className="text-sm text-signal">{error}</p>}
      <p className="font-mono text-xs text-muted-foreground" role="status">
        {rows.length} of {entries.length} entries{entries.length === LIMIT && ` (newest ${LIMIT})`}
      </p>
      <div className="glass overflow-auto font-mono text-xs" style={{ height: HEIGHT }} tabIndex={0}
        aria-label="Audit entries" onScroll={(e) => setScrollTop(e.currentTarget.scrollTop)}>
        <div className="relative min-w-[40rem]" style={{ height: rows.length * ROW }}>
          {visible.map((entry, i) => (
            <button
              key={entry.id}
              onClick={() => setSelected(entry)}
              aria-pressed={selected?.id === entry.id}
              className={cn("absolute inset-x-0 grid grid-cols-[5rem_8rem_14rem_1fr] items-center gap-3 border-b px-3 text-left hover:bg-white/5",
                selected?.id === entry.id && "bg-white/10")}
              style={{ top: (first + i) * ROW, height: ROW }}
            >
              <span className="text-muted-foreground">{new Date(entry.created_at).toLocaleTimeString("en-GB")}</span>
              <span className="truncate">{entry.actor}</span>
              <span className={cn("truncate", tone(entry.action))}>{entry.action}</span>
              <span className="truncate text-muted-foreground">{JSON.stringify(entry.detail).slice(0, 160)}</span>
            </button>
          ))}
        </div>
      </div>
      {selected && (
        <section className="glass p-4">
          <h2 className="font-mono text-xs">
            #{selected.id} · {selected.action} · run {selected.run_id?.slice(0, 8) ?? "—"}
          </h2>
          <pre className="mt-2 max-h-72 overflow-auto text-[11px] whitespace-pre-wrap" tabIndex={0}>
            {JSON.stringify(selected.detail, null, 2).slice(0, 20000)}
          </pre>
        </section>
      )}
    </div>
  );
}
