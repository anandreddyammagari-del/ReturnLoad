import { defineConfig } from "@playwright/test";
const web = process.env.E2E_WEB_URL;
export default defineConfig({
  testDir: "./e2e",
  timeout: 30000,
  use: { baseURL: process.env.E2E_API_URL || "http://127.0.0.1:8000" },
  webServer: web
    ? {
        command:
          "npm run dev -- --host 127.0.0.1 --port " +
          new URL(web).port +
          " --strictPort",
        url: web,
        env: { VITE_API_URL: process.env.E2E_API_URL!, VITE_DEMO: "true" },
        reuseExistingServer: false,
      }
    : undefined,
});
