import { createBrowserRouter, Link } from "react-router"
import { Welcome } from "@/pages/welcome"

export const router = createBrowserRouter([
  { path: "/", element: <Welcome /> },
  {
    path: "/share",
    lazy: async () => ({
      Component: (
        await import("@/features/sharing/public-share")
      ).PublicSharePage,
    }),
  },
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
          Component: (await import("@/features/dashboard/page")).DashboardPage,
        }),
      },
      ...[
        "search",
        "search/saved",
        "analytics",
        "analytics/:section",
        "reports",
        "reports/new",
        "reports/saved",
      ].map((path) => ({
        path,
        lazy: async () => ({
          Component: (await import("@/features/discovery/pages")).DiscoveryPage,
        }),
      })),
      {
        path: "ocr",
        lazy: async () => ({
          Component: (await import("@/features/ocr/pages")).OcrPage,
        }),
      },
      ...["reminders", "reminders/calendar"].map((path) => ({
        path,
        lazy: async () => ({
          Component: (await import("@/features/reminders/pages")).ReminderPage,
        }),
      })),
      ...["reminders/new", "reminders/:id"].map((path) => ({
        path,
        lazy: async () => ({
          Component: (await import("@/features/reminders/pages"))
            .ReminderEditor,
        }),
      })),
      ...(
        [
          ["notifications", "NotificationPage"],
          ["notifications/settings", "NotificationSettings"],
          ["notifications/history", "NotificationHistory"],
        ] as const
      ).map(([path, name]) => ({
        path,
        lazy: async () => ({
          Component: (await import("@/features/reminders/notifications"))[name],
        }),
      })),
      {
        path: "assets",
        lazy: async () => ({
          Component: (await import("@/features/assets/pages")).AssetsPage,
        }),
      },
      ...["deadlines", "deadlines/:id"].map((path) => ({
        path,
        lazy: async () => ({
          Component: (await import("@/features/finance/deadlines"))
            .DeadlinePage,
        }),
      })),
      ...[
        "finance",
        "finance/analytics",
        "finance/reports",
        "finance/calendar",
        "calendar",
      ].map((path) => ({
        path,
        lazy: async () => ({
          Component: (await import("@/features/finance/overview"))
            .FinanceOverview,
        }),
      })),
      ...(
        [
          "bills",
          "subscriptions",
          "insurance",
          "expenses",
          "claims",
          "budgets",
        ] as const
      ).flatMap((kind) =>
        [
          kind,
          kind + "/:id",
          ...(kind === "claims" ? ["insurance/claims"] : []),
        ].map((path) => ({
          path,
          lazy: async () => {
            const { Workspace } = await import("@/features/finance/pages")
            return { Component: () => <Workspace key={kind} kind={kind} /> }
          },
        })),
      ),
      {
        path: "assets/new",
        lazy: async () => ({
          Component: (await import("@/features/assets/pages")).AssetNewPage,
        }),
      },
      {
        path: "assets/insights",
        lazy: async () => ({
          Component: (await import("@/features/assets/pages")).InsightsPage,
        }),
      },
      {
        path: "assets/:id",
        lazy: async () => ({
          Component: (await import("@/features/assets/pages")).AssetDetailPage,
        }),
      },
      {
        path: "assets/:id/edit",
        lazy: async () => ({
          Component: (await import("@/features/assets/pages")).AssetEditPage,
        }),
      },
      {
        path: "warranties",
        lazy: async () => ({
          Component: (await import("@/features/assets/pages")).WarrantiesPage,
        }),
      },
      {
        path: "warranty-claims",
        lazy: async () => ({
          Component: (await import("@/features/assets/pages")).ClaimsPage,
        }),
      },
      {
        path: "services",
        lazy: async () => ({
          Component: (await import("@/features/assets/pages")).ServicesPage,
        }),
      },
      {
        path: "maintenance",
        lazy: async () => ({
          Component: (await import("@/features/assets/pages")).MaintenancePage,
        }),
      },
      {
        path: "vault",
        lazy: async () => ({
          Component: (await import("@/features/vault/pages")).Library,
        }),
      },
      {
        path: "vault/folders",
        lazy: async () => ({
          Component: (await import("@/features/vault/pages")).CollectionsPage,
        }),
      },
      {
        path: "vault/favourites",
        lazy: async () => ({
          Component: (await import("@/features/vault/pages")).FavouritesPage,
        }),
      },
      {
        path: "vault/recent",
        lazy: async () => ({
          Component: (await import("@/features/vault/pages")).RecentPage,
        }),
      },
      {
        path: "vault/trash",
        lazy: async () => ({
          Component: (await import("@/features/vault/pages")).TrashPage,
        }),
      },
      {
        path: "vault/documents/:id",
        lazy: async () => ({
          Component: (await import("@/features/vault/pages")).DocumentPage,
        }),
      },
      {
        path: "sharing",
        lazy: async () => ({
          Component: (
            await import("@/features/sharing/pages")
          ).SharingDashboard,
        }),
      },
      {
        path: "sharing/family",
        lazy: async () => ({
          Component: (
            await import("@/features/sharing/family")
          ).FamilyPage,
        }),
      },
      {
        path: "sharing/profiles",
        lazy: async () => ({
          Component: (
            await import("@/features/sharing/profiles")
          ).FamilyProfilesPage,
        }),
      },
      {
        path: "sharing/incoming",
        lazy: async () => ({
          Component: (
            await import("@/features/sharing/incoming")
          ).IncomingSharingPage,
        }),
      },
      {
        path: "sharing/outgoing",
        lazy: async () => ({
          Component: (
            await import("@/features/sharing/outgoing")
          ).OutgoingSharingPage,
        }),
      },
      {
        path: "sharing/links",
        lazy: async () => ({
          Component: (
            await import("@/features/sharing/links")
          ).SecureLinksPage,
        }),
      },
      {
        path: "sharing/emergency",
        lazy: async () => ({
          Component: (
            await import("@/features/sharing/emergency")
          ).EmergencyAccessPage,
        }),
      },
      {
        path: "profile",
        lazy: async () => ({
          Component: (await import("@/features/auth/account")).ProfilePage,
        }),
      },
      {
          path: "admin",
          lazy: async () => ({
            Component: (await import("@/features/admin/page")).AdminPage,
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
