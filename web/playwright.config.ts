import { defineConfig, devices } from "@playwright/test";

const channel = process.env.CI ? undefined : "chrome";

/** `pnpm build:e2e` first: the tests use the finished website and the real service. With SITE_URL, one that runs already. */
export default defineConfig({
  testDir: "e2e",
  // The service reads one document at a time, and the models have to load first.
  workers: 2,
  timeout: 120_000,
  expect: { timeout: 10_000 },
  use: { baseURL: process.env.SITE_URL ?? "http://127.0.0.1:3201", trace: "retain-on-failure", channel },
  projects: [
    { name: "computer", use: { ...devices["Desktop Chrome"], channel } },
    { name: "phone", use: { ...devices["Pixel 7"], viewport: { width: 375, height: 740 }, channel } },
  ],
  webServer: process.env.SITE_URL
    ? undefined
    : [
        { command: "node e2e/serve.mjs", port: 3201 },
        {
          command: "uv run uvicorn --factory editable_pdf.main:app --port 8201 --no-access-log",
          cwd: "../service",
          port: 8201,
          env: { EDITABLE_MODE: "public", EDITABLE_WEB_ORIGIN: "http://127.0.0.1:3201" },
        },
      ],
});
