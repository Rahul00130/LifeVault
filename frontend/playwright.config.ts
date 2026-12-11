import { defineConfig } from "@playwright/test"

export default defineConfig({
  testDir: "./tests",
  use: {
    baseURL: "http://127.0.0.1:5173",
    channel: process.env.LIFEVAULT_BROWSER_CHANNEL || undefined,
    reducedMotion: "reduce",
    colorScheme: "light",
  },
  webServer: [
    {
      command: "npm run preview -- --host 127.0.0.1 --port 5173 --strictPort",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: false,
    },
    {
      command: "npm run backend:e2e",
      url: "http://127.0.0.1:8000/api/v1/health",
      reuseExistingServer: false,
    },
  ],
})
