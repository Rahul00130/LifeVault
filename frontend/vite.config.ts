import { fileURLToPath, URL } from "node:url"
import tailwind from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

const proxy = {
  "/api/v1/auth": "http://127.0.0.1:8000",
  "/api/v1/vault": "http://127.0.0.1:8000",
  "/api/v1/assets": "http://127.0.0.1:8000",
  "/api/v1/finance": "http://127.0.0.1:8000",
  "/api/v1/reminders": "http://127.0.0.1:8000",
  "/api/v1/reminder-occurrences": "http://127.0.0.1:8000",
  "/api/v1/notifications": "http://127.0.0.1:8000",
  "/api/v1/dashboard": "http://127.0.0.1:8000",
  "/api/v1/users": "http://127.0.0.1:8000",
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
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self' http://127.0.0.1:8000; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
    },
  },
})
