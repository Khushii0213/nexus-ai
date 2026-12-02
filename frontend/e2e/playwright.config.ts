import { defineConfig } from "playwright/test";
export default defineConfig({
  testDir: ".",
  testMatch: "*.spec.ts",
  timeout: 90000,
  workers: 1,
  use: {
    baseURL: process.env.NEXUS_URL || "http://127.0.0.1:8000",
    trace: "retain-on-failure",
    channel: process.env.CHROME_CHANNEL,
  },
});
