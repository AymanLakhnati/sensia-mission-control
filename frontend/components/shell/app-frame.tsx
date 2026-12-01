"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { Nav } from "@/components/shell/nav";
import { TopBar } from "@/components/shell/top-bar";

/** Navigation and header around every page, except the full-screen intro. */
export function AppFrame({ children }: { children: ReactNode }) {
  if (usePathname() === "/demo") return <main>{children}</main>;
  return (
    <>
      <Nav />
      <div className="md:pl-24">
        <TopBar />
        <main className="mx-auto max-w-[100rem] px-4 pt-6 pb-28 md:px-8 md:pb-10">{children}</main>
        <footer className="px-4 pb-24 text-center text-xs text-muted-foreground md:pb-6">
          Demo: all companies, people and numbers are invented.
        </footer>
      </div>
    </>
  );
}
