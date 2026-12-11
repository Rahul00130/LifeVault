import { useEffect, type PropsWithChildren } from "react"
import { useTheme } from "@/store/theme"

export function ThemeProvider({ children }: PropsWithChildren) {
  const theme = useTheme((state) => state.theme)
  useEffect(() => {
    document.documentElement.dataset.theme = theme
  }, [theme])
  return children
}
