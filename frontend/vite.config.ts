import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    // Same origin as in production (nginx), so the session cookie works in dev too.
    proxy: { "/api": "http://localhost:8000" },
  },
});
