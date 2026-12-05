import type { NextConfig } from "next";

// Used only by the Dockerfile: builds the UI as static files into ./out,
// which the backend serves (app/hosted.py). Local dev keeps frontend/next.config.ts.
const config: NextConfig = {
  reactStrictMode: true,
  devIndicators: false,
  output: "export",
  trailingSlash: true,
  images: { unoptimized: true },
};

export default config;
