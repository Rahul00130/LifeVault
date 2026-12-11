import { create } from "zustand"
import { persist } from "zustand/middleware"

type Theme = "light" | "dark"

export const useTheme = create<{ theme: Theme; toggle: () => void }>()(
  persist(
    (set) => ({
      theme: window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light",
      toggle: () =>
        set(({ theme }) => ({ theme: theme === "light" ? "dark" : "light" })),
    }),
    { name: "lifevault-theme" },
  ),
)
