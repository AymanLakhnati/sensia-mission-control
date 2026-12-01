"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Rocket } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { useMission } from "@/components/mission-provider";
import { api, errorMessage } from "@/lib/api";
import type { DemoCase } from "@/lib/types";
import { cn } from "@/lib/utils";

const FIELD =
  "mt-1 w-full rounded-lg border border-input bg-white/[0.04] px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground/60";
const DEFAULT_MESSAGE = "We want to grow our business online. Can you help?";

const withScheme = (url: string) => (/^https?:\/\//i.test(url) ? url : `https://${url}`);

export function LaunchPanel() {
  const router = useRouter();
  const { refresh, offline } = useMission();
  const [mode, setMode] = useState<"demo" | "custom">("demo");
  const [cases, setCases] = useState<DemoCase[]>([]);
  const [caseId, setCaseId] = useState("lead-hot");
  const [url, setUrl] = useState("https://example.com");
  const [competitors, setCompetitors] = useState(["", ""]);
  const [message, setMessage] = useState("");
  const [budget, setBudget] = useState("");
  const [currency, setCurrency] = useState("AED");
  const [email, setEmail] = useState("");
  const [launching, setLaunching] = useState(false);

  // Retries when the API comes back.
  useEffect(() => {
    if (!offline) api.cases().then((r) => setCases(r.cases), () => {});
  }, [offline]);

  const selected = cases.find((c) => c.id === caseId);
  const takesUrl = mode === "custom" || Boolean(selected?.url_editable);

  async function deploy(event: FormEvent) {
    event.preventDefault();
    if (launching) return;
    setLaunching(true);
    const rivals = competitors.map((c) => c.trim()).filter(Boolean).map(withScheme);
    try {
      let body: Parameters<typeof api.createRun>[0];
      if (mode === "demo") {
        body = { case_id: caseId, competitors: rivals, ...(takesUrl && url.trim() ? { url: withScheme(url.trim()) } : {}) };
      } else {
        const site = withScheme(url.trim());
        const money = budget ? `\nMonthly budget: ${currency} ${budget}` : "";
        body = {
          text: `${message.trim() || DEFAULT_MESSAGE}${money}`,
          url: site,
          company: new URL(site).hostname.replace(/^www\./, ""),
          competitors: rivals,
          ...(email.trim() ? { sender_email: email.trim() } : {}),
        };
      }
      const { run_id } = await api.createRun(body);
      router.push(`/?run=${run_id}`, { scroll: false });
      void refresh();
    } catch (error) {
      toast.error(errorMessage(error));
    }
    setTimeout(() => setLaunching(false), 900); // let the animation finish; also stops double launches
  }

  return (
    <form onSubmit={deploy} className="glass flex min-w-0 flex-col gap-3 p-4 xl:h-[600px] xl:overflow-y-auto">
      <h2 className="text-sm font-semibold">Launch</h2>
      <div role="group" aria-label="Request source" className="grid grid-cols-2 gap-1 rounded-lg bg-black/30 p-1">
        {(["demo", "custom"] as const).map((value) => (
          <button
            key={value}
            type="button"
            aria-pressed={mode === value}
            onClick={() => setMode(value)}
            className={cn("rounded-md py-1.5 text-xs text-muted-foreground", mode === value && "bg-white/10 text-foreground")}
          >
            {value === "demo" ? "Demo case" : "Any website"}
          </button>
        ))}
      </div>

      {mode === "demo" && (
        <>
          <label className="text-xs text-muted-foreground">
            Case
            <select value={caseId} onChange={(e) => setCaseId(e.target.value)} className={cn(FIELD, "bg-[#11131a]")}>
              {cases.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </select>
          </label>
          {selected && (
            <p className="max-h-32 overflow-y-auto rounded-lg bg-black/30 p-3 text-xs whitespace-pre-wrap text-muted-foreground">
              {selected.text}
            </p>
          )}
        </>
      )}

      {takesUrl && (
        <label className="text-xs text-muted-foreground">
          Website URL
          <input value={url} onChange={(e) => setUrl(e.target.value)} required={mode === "custom"}
            inputMode="url" placeholder="yourclient.com" className={FIELD} />
        </label>
      )}

      {takesUrl && (
        <fieldset className="text-xs text-muted-foreground">
          <legend>Competitors (optional)</legend>
          {competitors.map((value, index) => (
            <input
              key={index}
              aria-label={`Competitor ${index + 1} URL`}
              value={value}
              onChange={(e) => setCompetitors(competitors.with(index, e.target.value))}
              inputMode="url"
              placeholder={`competitor${index + 1}.com`}
              className={FIELD}
            />
          ))}
        </fieldset>
      )}

      {mode === "custom" && (
        <>
          <label className="text-xs text-muted-foreground">
            Message
            <textarea value={message} onChange={(e) => setMessage(e.target.value)} rows={3}
              placeholder={DEFAULT_MESSAGE} className={FIELD} />
          </label>
          <div className="grid grid-cols-[1fr_5.5rem] gap-2">
            <label className="text-xs text-muted-foreground">
              Monthly budget
              <input value={budget} onChange={(e) => setBudget(e.target.value.replace(/\D/g, ""))}
                inputMode="numeric" placeholder="12000" className={FIELD} />
            </label>
            <label className="text-xs text-muted-foreground">
              Currency
              <select value={currency} onChange={(e) => setCurrency(e.target.value)} className={cn(FIELD, "bg-[#11131a]")}>
                <option>AED</option>
                <option>EUR</option>
                <option>USD</option>
              </select>
            </label>
          </div>
          <label className="text-xs text-muted-foreground">
            Contact email (optional)
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.example" className={FIELD} />
          </label>
        </>
      )}

      <motion.button
        type="submit"
        disabled={launching || offline}
        whileHover={{ scale: 1.015 }}
        whileTap={{ scale: 0.96 }}
        className="relative mt-auto flex shrink-0 items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-signal to-[#ff5c3d] py-3.5 font-heading text-base font-semibold text-white shadow-[0_0_30px_rgb(255_45_85/0.35)] disabled:opacity-60"
      >
        <AnimatePresence>
          {launching && (
            <motion.span
              key="shockwave"
              aria-hidden
              className="absolute inset-0 rounded-xl border-2 border-signal"
              initial={{ opacity: 0.9, scale: 1 }}
              animate={{ opacity: 0, scale: 1.18 }}
              transition={{ duration: 0.8, ease: "easeOut" }}
            />
          )}
        </AnimatePresence>
        <motion.span
          aria-hidden
          animate={launching ? { x: [0, 6, 40], y: [0, -6, -40], opacity: [1, 1, 0] } : { x: 0, y: 0, opacity: 1 }}
          transition={{ duration: launching ? 0.7 : 0.2 }}
        >
          <Rocket className="size-5" />
        </motion.span>
        {launching ? "Deploying…" : "Deploy agents"}
      </motion.button>
    </form>
  );
}
