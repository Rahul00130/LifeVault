import { fileURLToPath, URL } from "node:url"
import tailwind from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

const backend = process.env.LIFEVAULT_BACKEND_ORIGIN || "http://127.0.0.1:8000"
const proxy = {
  "/api/v1/health": backend,
  "/api/v1/ready": backend,
  "/api/v1/auth": backend,
  "/api/v1/admin": backend,
  "/api/v1/vault": backend,
  "/api/v1/assets": backend,
  "/api/v1/finance": backend,
  "/api/v1/reminders": backend,
  "/api/v1/reminder-occurrences": backend,
  "/api/v1/notifications": backend,
  "/api/v1/dashboard": backend,
  "/api/v1/discovery": backend,
  "/api/v1/family": backend,
  "/api/v1/sharing": backend,
  "/api/v1/sharing/emergency": backend,
  "/api/v1/public/sharing": backend,
  "/api/v1/users": backend,
}
const headers = {
  "Referrer-Policy": "no-referrer",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}

export default defineConfig({
  plugins: [react(), tailwind()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: { host: "127.0.0.1", port: 5173, proxy, headers },
  preview: {
    proxy,
    headers: {
      ...headers,
      "Content-Security-Policy":
        `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self' ${backend}; frame-ancestors 'none'; base-uri 'self'; form-action 'self'`,
    },
  },
})
