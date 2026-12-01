/** How each drafted action looks. All values are rendered as text. */

import { CalendarClock, Hash, Mail } from "lucide-react";

import type { Approval } from "@/lib/types";

const LANGUAGES: Record<string, string> = { en: "English", fr: "French", es: "Spanish", ar: "Arabic" };

const text = (value: unknown) => (typeof value === "string" || typeof value === "number" ? String(value) : "");

function EmailPreview({ args, language, body }: { args: Approval["args"]; language?: string; body?: React.ReactNode }) {
  return (
    <div className="overflow-hidden rounded-xl border bg-[#f6f7f9] text-[#1c1f26]">
      <div className="space-y-1 border-b border-black/10 bg-white px-4 py-3 text-xs">
        <p className="flex items-center gap-2 text-black/50">
          <Mail className="size-3.5" aria-hidden /> Email draft
          {language && <span className="ml-auto rounded-full bg-black/5 px-2 py-0.5">{LANGUAGES[language] ?? language}</span>}
        </p>
        <p>
          <span className="inline-block w-14 text-black/50">From</span>Sensia Growth Team
        </p>
        <p className="break-all">
          <span className="inline-block w-14 text-black/50">To</span>
          {text(args.to)}
        </p>
        <p className="pt-1 font-heading text-sm font-semibold">{text(args.subject)}</p>
      </div>
      {body ?? (
        <p lang={language} dir="auto" className="px-4 py-4 text-sm leading-relaxed break-words whitespace-pre-wrap">
          {text(args.body)}
        </p>
      )}
    </div>
  );
}

function DealPreview({ args }: { args: Approval["args"] }) {
  const score = Number(args.score);
  return (
    <div className="rounded-xl border bg-white/[0.03] p-4">
      <div className="flex flex-wrap items-start gap-3">
        <div className="mr-auto">
          <p className="text-[11px] text-muted-foreground uppercase">CRM deal</p>
          <p className="font-heading text-lg font-semibold">{text(args.company)}</p>
          <p className="text-xs break-all text-muted-foreground">
            {text(args.contact_name)} · {text(args.contact_email)}
          </p>
        </div>
        <span className="rounded-full border border-live/50 px-3 py-1 text-xs text-live">{text(args.stage)}</span>
      </div>
      <div className="mt-4 grid grid-cols-2 gap-3">
        <div className="rounded-lg bg-black/30 p-3">
          <p className="text-[11px] text-muted-foreground">Lead score</p>
          <p className="font-heading text-2xl font-semibold">{score}</p>
          <div className="mt-1 h-1.5 rounded-full bg-white/10" aria-hidden>
            <div className="h-full rounded-full bg-live" style={{ width: `${score}%` }} />
          </div>
        </div>
        <div className="rounded-lg bg-black/30 p-3">
          <p className="text-[11px] text-muted-foreground">Monthly value</p>
          <p className="font-heading text-2xl font-semibold">AED {Number(args.value_aed_monthly).toLocaleString("en")}</p>
        </div>
      </div>
      {text(args.notes) && (
        <p className="mt-3 max-h-40 overflow-y-auto text-xs whitespace-pre-wrap text-muted-foreground" tabIndex={0}>
          {text(args.notes)}
        </p>
      )}
    </div>
  );
}

function ReportPreview({ args }: { args: Approval["args"] }) {
  return (
    <div className="rounded-xl border bg-[#1a1d21] p-4">
      <p className="flex items-center gap-1 text-xs text-muted-foreground">
        <Hash className="size-3.5" aria-hidden />
        {text(args.channel).replace(/^#/, "")}
      </p>
      <div className="mt-3 flex gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-signal font-heading font-bold text-white" aria-hidden>
          S
        </span>
        <div className="min-w-0">
          <p className="text-sm font-semibold">
            Mission Control <span className="rounded bg-white/10 px-1 text-[10px] text-muted-foreground">APP</span>
          </p>
          <div className="mt-1 border-l-4 border-live/70 pl-3">
            <p className="text-sm font-semibold">{text(args.title)}</p>
            <p dir="auto" className="text-sm break-words whitespace-pre-wrap">{text(args.body)}</p>
          </div>
        </div>
      </div>
    </div>
  );
}

export function Preview({ approval, emailBody }: { approval: Approval; emailBody?: React.ReactNode }) {
  const { tool, args } = approval;
  if (tool === "send_email") return <EmailPreview args={args} language={approval.review?.language} body={emailBody} />;
  if (tool === "create_crm_deal") return <DealPreview args={args} />;
  if (tool === "post_report") return <ReportPreview args={args} />;
  return (
    <div className="rounded-xl border p-4 text-sm">
      <p className="flex items-center gap-2 font-semibold">
        <CalendarClock className="size-4" aria-hidden /> Follow-up on {text(args.due_date)}
      </p>
      <p className="mt-1 text-muted-foreground">
        {text(args.contact_email)}: {text(args.note)}
      </p>
    </div>
  );
}
