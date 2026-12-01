"use client";

import { BarChart3, FlaskConical, Radar, ScrollText, ShieldCheck, Users } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { useMission } from "@/components/mission-provider";
import { cn } from "@/lib/utils";

const ITEMS = [
  { href: "/", label: "Mission", icon: Radar },
  { href: "/leads", label: "Leads", icon: Users },
  { href: "/reports", label: "Reports", icon: BarChart3 },
  { href: "/approvals", label: "Approvals", icon: ShieldCheck },
  { href: "/evals", label: "Evals", icon: FlaskConical },
  { href: "/audit", label: "Audit", icon: ScrollText },
];

/** Left rail on desktop, bottom bar on phones. */
export function Nav() {
  const path = usePathname();
  const waiting = useMission().pending.length;

  return (
    <nav
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-30 flex justify-around border-t bg-night/90 p-1 backdrop-blur-xl md:inset-y-0 md:right-auto md:w-24 md:flex-col md:justify-start md:gap-1 md:border-t-0 md:border-r md:p-2"
    >
      <div className="mb-4 hidden justify-center pt-3 md:flex" aria-hidden>
        <span className="grid size-10 place-items-center rounded-full border border-live/60">
          <span className="size-3 rounded-full bg-signal" />
        </span>
      </div>
      {ITEMS.map(({ href, label, icon: Icon }) => {
        const active = path === href;
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "relative flex flex-1 flex-col items-center gap-1 rounded-xl px-1 py-2 text-[11px] text-muted-foreground transition-colors hover:bg-white/5 hover:text-foreground md:flex-none md:py-3",
              active && "bg-white/[0.07] text-foreground",
            )}
          >
            <Icon className={cn("size-5", active && "text-live")} aria-hidden />
            {label}
            {href === "/approvals" && waiting > 0 && (
              <span className="absolute top-1 right-1 min-w-4 rounded-full bg-signal px-1 text-center text-[10px] font-semibold text-white md:right-4">
                {waiting}
                <span className="sr-only"> waiting</span>
              </span>
            )}
          </Link>
        );
      })}
    </nav>
  );
}
