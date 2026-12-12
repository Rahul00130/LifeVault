import { Link } from "react-router"
import { ArrowRight, Fingerprint, Monitor, ShieldCheck } from "lucide-react"
import { BackendStatus } from "@/components/feedback/backend-status"
import { Brand, SecurityArt, ThemeSwitch } from "@/features/auth/components"

export function Welcome() {
  return (
    <div className="lv-auth lv-home">
      <header className="lv-header">
        <Brand />
        <nav className="lv-header-nav" aria-label="Main navigation">
          <a href="#security">Security</a>
          <Link to="/login">Sign in</Link>
          <ThemeSwitch />
        </nav>
      </header>
      <main className="lv-home-main">
        <section className="lv-home-hero">
          <div>
            <p className="lv-kicker">Personal life management</p>
            <h1>
              Life<span>Vault</span>
            </h1>
            <h2>A more considered home for your life.</h2>
            <p className="lv-muted">
              Start with a secure account. Verify your email, choose two-factor
              authentication, and see which devices are signed in.
            </p>
            <div className="lv-home-actions">
              <Link className="lv-primary" to="/register">
                Create account <ArrowRight size={18} />
              </Link>
              <Link className="lv-secondary" to="/login">
                Sign in
              </Link>
            </div>
            <BackendStatus />
          </div>
          <SecurityArt />
        </section>
        <section id="security" aria-labelledby="security-heading">
          <p className="lv-kicker">Security</p>
          <h2 id="security-heading">Control your account</h2>
          <div className="lv-grid">
            <article className="lv-panel lv-tile">
              <ShieldCheck />
              <h3>Verified identity</h3>
              <p>
                Confirm that you can access the email address you use to sign
                in.
              </p>
            </article>
            <article className="lv-panel lv-tile">
              <Fingerprint />
              <h3>Two-factor authentication</h3>
              <p>
                Pair an authenticator app and save recovery codes for later.
              </p>
            </article>
            <article className="lv-panel lv-tile">
              <Monitor />
              <h3>Device sessions</h3>
              <p>
                Review active sessions and sign out devices from your account.
              </p>
            </article>
          </div>
        </section>
      </main>
      <footer className="lv-footer">
        <Brand />
        <Link to="/notice">Privacy and development terms</Link>
        <span>Document workflows are planned.</span>
      </footer>
    </div>
  )
}
