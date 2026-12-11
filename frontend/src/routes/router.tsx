import { createBrowserRouter, Link } from "react-router"
import { Welcome } from "@/pages/welcome"

export const router = createBrowserRouter([
  { path: "/", element: <Welcome /> },
  {
    path: "*",
    element: (
      <main className="welcome-main">
        <div className="welcome-card">
          <h1>Page unavailable</h1>
          <Link className="underline" to="/">
            Return to LifeVault
          </Link>
        </div>
      </main>
    ),
  },
])
