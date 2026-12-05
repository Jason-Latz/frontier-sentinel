import { defineConfig } from "@playwright/test";

export const BASE_URL = (process.env.E2E_BASE_URL || "https://jason-latz--frontier-sentinel-dashboard-web.us-east.modal.run").replace(/\/$/, "");

export default defineConfig({
  testDir: "tests",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  reporter: [["list"]],
  globalTeardown: "./tests/teardown.ts",
  use: {
    baseURL: BASE_URL,
    browserName: "chromium",
    viewport: { width: 1440, height: 900 },
    trace: "off",
  },
});
