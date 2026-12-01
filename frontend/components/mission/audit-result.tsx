"use client";

import { useEffect, useState } from "react";

import { api, errorMessage } from "@/lib/api";
import type { WebsiteAudit } from "@/lib/types";
import { cn } from "@/lib/utils";

const SEVERITY = { high: "text-signal", medium: "text-amber-300", low: "text-muted-foreground" };

export function AuditResult({ url }: { url: string }) {
  const [audit, setAudit] = useState<WebsiteAudit | null>(null);

  useEffect(() => {
    let stale = false;
    setAudit(null);
    api
      .auditWebsite(url)
      .catch((error): WebsiteAudit => ({ ok: false, error: errorMessage(error) }))
      .then((result) => !stale && setAudit(result));
    return () => {
      stale = true;
    };
  }, [url]);

  return (
    <section className="glass p-4" aria-live="polite">
      <h2 className="text-sm font-semibold break-all">Website audit: {url}</h2>
      {!audit && <p className="mt-3 font-mono text-xs text-live">Auditing... PageSpeed can take up to 45 s.</p>}
      {audit && !audit.ok && <p className="mt-3 text-sm text-signal">{audit.error}</p>}
      {audit?.ok && (
        <>
          <p className="mt-1 text-xs text-muted-foreground">
            {audit.html.platform ?? "Platform not detected"} · {audit.html.response_ms} ms ·{" "}
            {audit.pagespeed.available ? "PageSpeed included" : `${audit.pagespeed.error} (HTML audit only)`}
          </p>
          <ul className="mt-3 space-y-1.5 text-sm">
            {audit.issues.map((issue) => (
              <li key={issue.message} className="grid grid-cols-[4.5rem_1fr] gap-2">
                <span className={cn("font-mono text-xs uppercase", SEVERITY[issue.severity])}>{issue.severity}</span>
                <span>{issue.message}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
