import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: !!process.env.CI,
  timeout: 45_000,
  expect: { timeout: 10_000 },
  outputDir: "../reports/e2e/artifacts",
  reporter: [
    ["list"],
    ["html", { outputFolder: "../reports/e2e/html", open: "never" }],
    ["junit", { outputFile: "../reports/e2e/junit.xml" }],
  ],
  use: {
    baseURL: "http://127.0.0.1:5180",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    ...devices["Desktop Chrome"],
    channel: process.env.E2E_BROWSER_CHANNEL || undefined,
  },
  webServer: [
    {
      command: `"${process.env.E2E_PYTHON || "python"}" e2e_server.py`,
      cwd: "../backend",
      url: "http://127.0.0.1:8091/api/health",
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: "npm run dev -- --port 5180 --strictPort",
      url: "http://127.0.0.1:5180",
      env: { API_PROXY_TARGET: "http://127.0.0.1:8091" },
      reuseExistingServer: false,
    },
  ],
});
