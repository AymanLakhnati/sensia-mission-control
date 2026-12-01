import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Space_Grotesk } from "next/font/google";
import type { ReactNode } from "react";
import { Toaster } from "sonner";

import { MissionProvider } from "@/components/mission-provider";
import { AppFrame } from "@/components/shell/app-frame";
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
          <AppFrame>{children}</AppFrame>
        </MissionProvider>
        <Toaster theme="dark" position="top-right" offset={72} richColors />
      </body>
    </html>
  );
}
