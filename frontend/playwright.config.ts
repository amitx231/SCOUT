import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./tests",
  testMatch: "**/*.spec.ts",
  workers: 1,
  use: {
    baseURL: process.env.SCOUT_E2E_URL ?? "http://localhost:3000",
    trace: "retain-on-failure",
    launchOptions: process.env.SCOUT_BROWSER_EXECUTABLE ? { executablePath: process.env.SCOUT_BROWSER_EXECUTABLE } : undefined,
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "mobile", use: { ...devices["Pixel 7"], browserName: "chromium" } },
  ],
});
