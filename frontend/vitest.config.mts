import { defineConfig } from "vitest/config";

export default defineConfig({
  // The reducer tests need no CSS; this stops Vite loading the Tailwind PostCSS config.
  css: { postcss: {} },
  test: { include: ["tests/**/*.test.ts"] },
});
