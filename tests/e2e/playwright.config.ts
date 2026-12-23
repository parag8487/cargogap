import { defineConfig, devices } from "@playwright/test";

import { FRONT, SERVERS } from "./servers";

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
  use: { baseURL: SERVERS.local.url, trace: "retain-on-failure" },
  projects: [
    {
      name: "desktop",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
  ],
  webServer: [
    ...Object.values(SERVERS).map(({ url, port, mode }) => ({
      command: `uv run --project ../../backend python server.py ${port} ${mode}`,
      url: `${url}/api/health`,
      timeout: 90_000,
      reuseExistingServer: false,
    })),
    {
      command: "npm run preview:front --prefix ../../frontend",
      url: FRONT,
      timeout: 30_000,
      reuseExistingServer: false,
    },
  ],
});
