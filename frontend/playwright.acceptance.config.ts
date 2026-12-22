import { defineConfig } from "@playwright/test"
import isolated from "./playwright.sharing.config"

const build = process.env.LIFEVAULT_ACCEPTANCE_BUILD
if (build && !/^build-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(build)) {
  throw new Error("Expected a build directory named build-<UUID>")
}
const servers = isolated.webServer
if (!Array.isArray(servers)) throw new Error("Missing isolated test servers")

export default defineConfig({
  ...isolated,
  webServer: servers.map((server, index) =>
    build && index === 0
      ? {
          ...server,
          command: `npm run preview -- --host 127.0.0.1 --port 5174 --strictPort --outDir ../.cache/${build}`,
        }
      : server,
  ),
  testMatch: "*.spec.ts",
  timeout: 600000,
})
