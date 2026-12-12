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
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </ThemeProvider>
  </StrictMode>,
)
