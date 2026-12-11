import { LazyMotion, domAnimation, useReducedMotion } from "framer-motion"
import * as m from "framer-motion/m"
import { Moon, Sun } from "lucide-react"
import { BackendStatus } from "@/components/feedback/backend-status"
import { Button } from "@/components/ui/button"
import { useTheme } from "@/store/theme"

export function Welcome() {
  const { theme, toggle } = useTheme()
  const reduceMotion = useReducedMotion()
  const ThemeIcon = theme === "dark" ? Sun : Moon

  return (
    <LazyMotion features={domAnimation} strict>
      <div className="welcome-shell">
        <header className="topbar">
          <a href="/" className="wordmark">
            <img src="/vault.svg" width="35" height="35" alt="" />
            LifeVault
          </a>
          <Button
            variant="outline"
            size="icon"
            type="button"
            onClick={toggle}
            aria-label={
              theme === "dark"
                ? "Switch to light theme"
                : "Switch to dark theme"
            }
          >
            <ThemeIcon size={19} aria-hidden />
          </Button>
        </header>
        <main id="main-content" className="welcome-main">
          <m.div
            className="welcome-card"
            initial={reduceMotion ? false : { opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.35 }}
          >
            <img
              className="hero-mark"
              src="/vault.svg"
              width="84"
              height="84"
              alt=""
            />
            <p className="eyebrow">Personal Life Management System</p>
            <h1>
              Life<span>Vault</span>
            </h1>
            <p className="tagline">
              Secure Your Documents. Simplify Your Life.
            </p>
            <BackendStatus />
          </m.div>
        </main>
      </div>
    </LazyMotion>
  )
}
