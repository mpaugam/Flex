// End-to-end tests: the real API (fresh data, no pose model) and the Vite dev server.
// Run from frontend/: npx playwright test (PYTHON points to the backend's Python).
import { defineConfig } from "@playwright/test";
import path from "node:path";

const python =
  process.env.PYTHON ??
  (process.platform === "win32" ? path.resolve("../backend/.venv/Scripts/python.exe") : "python");
const server = path.resolve("../backend/scripts/e2e_server.py");

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  fullyParallel: false,
  workers: 1, // one shared server and database
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: "http://localhost:5173",
    viewport: { width: 1440, height: 900 },
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: `"${python}" "${server}"`,
      url: "http://127.0.0.1:8000/api/health",
      timeout: 120_000,
      reuseExistingServer: false,
    },
    {
      command: "npm run dev -- --port 5173 --strictPort",
      url: "http://localhost:5173",
      timeout: 60_000,
      reuseExistingServer: false,
    },
  ],
});
