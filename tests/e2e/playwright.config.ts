import { defineConfig, devices } from "@playwright/test";

const port = process.env["CARGOGAP_E2E_PORT"] ?? "8011";
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: ".",
  // Every test makes its own case, so tests can share one server and run side by side.
  fullyParallel: true,
  workers: 4,
  forbidOnly: Boolean(process.env["CI"]),
  retries: 0,
  reporter: [["list"]],
  timeout: 45_000,
  expect: { timeout: 10_000 },
  use: { baseURL, trace: "retain-on-failure" },
  projects: [
    {
      name: "desktop",
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1440, height: 900 },
      },
    },
  ],
  webServer: {
    command: "uv run --project ../../backend python server.py",
    url: `${baseURL}/api/health`,
    timeout: 90_000,
    reuseExistingServer: false,
  },
});
