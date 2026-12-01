"use client";

import { Command } from "cmdk";
import { FlaskConical, Globe, Play, ShieldCheck } from "lucide-react";
import { useRouter } from "next/navigation";
import { Dialog } from "radix-ui";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { useMission } from "@/components/mission-provider";
import { Button } from "@/components/ui/button";
import { api, errorMessage } from "@/lib/api";

const ITEM =
  "flex cursor-pointer items-center gap-3 rounded-lg px-3 py-2.5 text-sm data-[selected=true]:bg-white/10";

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const [askUrl, setAskUrl] = useState(false); // second page: type a website
  const [text, setText] = useState("");
  const router = useRouter();
  const { refresh } = useMission();

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setOpen((value) => !value);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    setAskUrl(false);
    setText("");
  }, [open]);

  const close = (then: () => void) => {
    setOpen(false);
    then();
  };

  const runLeadHot = () =>
    close(async () => {
      try {
        const { run_id } = await api.createRun({ case_id: "lead-hot" });
        router.push(`/?run=${run_id}`);
        void refresh();
      } catch (error) {
        toast.error(errorMessage(error));
      }
    });

  const runEvals = () =>
    close(() => {
      toast.promise(
        api.runEvals().finally(() => void refresh()),
        {
          loading: "Running the eval suite...",
          success: (b) => `Evals: ${b.cases_passed}/${b.cases_total} cases, ${b.checks_passed}/${b.checks_total} checks`,
          error: errorMessage,
        },
      );
    });

  const audit = () => text.trim() && close(() => router.push(`/?audit=${encodeURIComponent(text.trim())}`));

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        <Button variant="outline" size="sm" className="gap-2 font-mono text-xs">
          Commands <kbd className="rounded border px-1.5 text-[10px] text-muted-foreground">Ctrl K</kbd>
        </Button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm" />
        <Dialog.Content
          aria-describedby={undefined}
          className="glass fixed top-[18vh] left-1/2 z-50 w-[min(34rem,92vw)] -translate-x-1/2 !bg-[#0d0f15]/95 p-2 shadow-2xl"
        >
          <Dialog.Title className="sr-only">Command palette</Dialog.Title>
          <Command label="Commands" shouldFilter={!askUrl}>
            <Command.Input
              value={text}
              onValueChange={setText}
              placeholder={askUrl ? "Website URL, then Enter" : "Type a command..."}
              className="w-full border-b bg-transparent px-3 py-3 text-sm outline-none placeholder:text-muted-foreground"
              onKeyDown={(event) => {
                if (askUrl && event.key === "Enter") {
                  event.preventDefault();
                  audit();
                }
              }}
            />
            <Command.List className="max-h-72 overflow-y-auto pt-2">
              {askUrl ? (
                <Command.Item value="audit-this" onSelect={audit} className={ITEM}>
                  <Globe className="size-4 text-live" aria-hidden />
                  <span className="truncate">Audit {text || "..."}</span>
                </Command.Item>
              ) : (
                <>
                  <Command.Empty className="px-3 py-6 text-center text-sm text-muted-foreground">
                    No matching command.
                  </Command.Empty>
                  <Command.Item onSelect={runLeadHot} className={ITEM}>
                    <Play className="size-4 text-live" aria-hidden /> Run lead-hot
                  </Command.Item>
                  <Command.Item
                    onSelect={() => {
                      setAskUrl(true);
                      setText("");
                    }}
                    className={ITEM}
                  >
                    <Globe className="size-4 text-live" aria-hidden /> Audit a website…
                  </Command.Item>
                  <Command.Item onSelect={runEvals} className={ITEM}>
                    <FlaskConical className="size-4 text-pass" aria-hidden /> Run eval suite
                  </Command.Item>
                  <Command.Item onSelect={() => close(() => router.push("/approvals"))} className={ITEM}>
                    <ShieldCheck className="size-4 text-signal" aria-hidden /> Open approvals
                  </Command.Item>
                </>
              )}
            </Command.List>
          </Command>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
