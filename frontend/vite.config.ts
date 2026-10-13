/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    // Same origin as in production (nginx), so the session cookie works in dev too.
    proxy: { "/api": "http://localhost:8000" },
  },
  // Unit tests only; the end-to-end tests in e2e/ run with Playwright.
  test: { include: ["src/**/*.test.ts"] },
});
