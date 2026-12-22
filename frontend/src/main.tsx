import "@/styles/vault.css"
import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { RouterProvider } from "react-router/dom"
import { ThemeProvider } from "@/layouts/theme-provider"
import { router } from "@/routes/router"
import "@/styles/global.css"
import "@/styles/auth.css"

const root = document.getElementById("root")
if (!root) throw new Error("Application root is missing")
const queryClient = new QueryClient()

createRoot(root).render(
  <StrictMode>
    <ThemeProvider>
      {import.meta.env.VITE_LIFEVAULT_MODE === "demo" && (
        <aside className="demo-ribbon" aria-label="Synthetic demo">
          <strong>Synthetic demo</strong> · Sample files only · PDF text extraction, no live OCR
          {" · "}<a href="/api/v1/health/sample/camera.pdf" download>Download sample invoice</a>
          {" · "}<a href="/api/v1/health/sample/warranty.png" download>Sample image</a>
        </aside>
      )}
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </ThemeProvider>
  </StrictMode>,
)
