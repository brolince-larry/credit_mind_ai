import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The dev server forwards API calls, so the browser needs no cross-origin setup.
const api = process.env.CREDITMIND_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: { host: "127.0.0.1", proxy: { "/v1": api, "/health": api } },
  test: { environment: "jsdom", globals: true },
});
