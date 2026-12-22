import { defineConfig } from "@playwright/test"

export default defineConfig({
  testDir: "./tests",
  testMatch: "sharing.spec.ts",
  workers: 1,
  timeout: 300000,
  retries: 0,
  expect: { timeout: 15000 },
  use: {
    baseURL: "http://127.0.0.1:5174",
    channel: "msedge",
    reducedMotion: "reduce",
    actionTimeout: 20000,
    colorScheme: "light",
    // A failed page can contain raw invitation tokens and private links.
    screenshot: "off",
  },
  webServer: [
    {
      command: "npm run preview -- --host 127.0.0.1 --port 5174 --strictPort" +
        (process.env.LIFEVAULT_SHARING_BUILD === "isolated" ? " --outDir ../.cache/sharing-build" : ""),
      url: "http://127.0.0.1:5174",
      reuseExistingServer: false,
      timeout: 120000,
    },
    {
      command: "..\\.venv\\Scripts\\python.exe browser_test_server.py",
      cwd: "../backend",
      url: "http://127.0.0.1:8001/api/v1/health",
      reuseExistingServer: false,
      timeout: 120000,
    },
  ],
})
