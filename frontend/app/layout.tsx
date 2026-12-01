import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Space_Grotesk } from "next/font/google";
import type { ReactNode } from "react";
import { Toaster } from "sonner";

import { MissionProvider } from "@/components/mission-provider";
import { Nav } from "@/components/shell/nav";
import { TopBar } from "@/components/shell/top-bar";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const space = Space_Grotesk({ subsets: ["latin"], variable: "--font-space" });
const jetbrains = JetBrains_Mono({ subsets: ["latin"], variable: "--font-jetbrains" });

export const metadata: Metadata = {
  title: "Sensia Mission Control",
  description: "Multi-agent growth operations with a human approval gate.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${space.variable} ${jetbrains.variable}`}>
      <body className="font-sans antialiased">
        <div className="backdrop" aria-hidden />
        <MissionProvider>
          <Nav />
          <div className="md:pl-24">
            <TopBar />
            <main className="mx-auto max-w-[100rem] px-4 pt-6 pb-28 md:px-8 md:pb-10">{children}</main>
            <footer className="px-4 pb-24 text-center text-xs text-muted-foreground md:pb-6">
              Demo: all companies, people and numbers are invented.
            </footer>
          </div>
        </MissionProvider>
        <Toaster theme="dark" position="top-right" offset={72} richColors />
      </body>
    </html>
  );
}
