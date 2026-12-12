import { createBrowserRouter, Link } from "react-router"
import { Welcome } from "@/pages/welcome"

export const router = createBrowserRouter([
  { path: "/", element: <Welcome /> },
  {
    lazy: async () => ({
      Component: (await import("@/features/auth/account")).GuestGate,
    }),
    children: [
      {
        path: "/login",
        lazy: async () => ({
          Component: (await import("@/features/auth/public-pages")).LoginPage,
        }),
      },
      {
        path: "/register",
        lazy: async () => ({
          Component: (await import("@/features/auth/public-pages"))
            .RegisterPage,
        }),
      },
    ],
  },
  {
    path: "/verify-pending",
    lazy: async () => ({
      Component: (await import("@/features/auth/public-pages"))
        .VerifyPendingPage,
    }),
  },
  {
    path: "/verify-email",
    lazy: async () => ({
      Component: (await import("@/features/auth/public-pages")).VerifyPage,
    }),
  },
  {
    path: "/forgot-password",
    lazy: async () => ({
      Component: (await import("@/features/auth/public-pages")).ForgotPage,
    }),
  },
  {
    path: "/reset-password",
    lazy: async () => ({
      Component: (await import("@/features/auth/public-pages")).ResetPage,
    }),
  },
  {
    path: "/reset-success",
    lazy: async () => ({
      Component: (await import("@/features/auth/public-pages"))
        .ResetSuccessPage,
    }),
  },
  {
    path: "/challenge",
    lazy: async () => ({
      Component: (await import("@/features/auth/public-pages")).ChallengePage,
    }),
  },
  {
    path: "/notice",
    lazy: async () => ({
      Component: (await import("@/features/auth/public-pages")).NoticePage,
    }),
  },
  {
    path: "/app",
    lazy: async () => ({
      Component: (await import("@/features/auth/account")).AccountShell,
    }),
    children: [
      {
        index: true,
        lazy: async () => ({
          Component: (await import("@/features/auth/account")).OverviewPage,
        }),
      },
      {
        path: "profile",
        lazy: async () => ({
          Component: (await import("@/features/auth/account")).ProfilePage,
        }),
      },
      {
        path: "security",
        lazy: async () => ({
          Component: (await import("@/features/auth/account")).SecurityPage,
        }),
      },
      {
        path: "sessions",
        lazy: async () => ({
          Component: (await import("@/features/auth/account")).SessionsPage,
        }),
      },
      {
        path: "activity",
        lazy: async () => ({
          Component: (await import("@/features/auth/account")).ActivityPage,
        }),
      },
    ],
  },
  {
    path: "*",
    element: (
      <main className="lv-load">
        <h1>Page unavailable</h1>
        <Link to="/">Return to LifeVault</Link>
      </main>
    ),
  },
])
