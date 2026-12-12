import { useId } from "react"
import { useCallback, useState } from "react"
import type { FormEvent, ReactNode } from "react"
import { Link } from "react-router"
import {
  ArrowLeft,
  Eye,
  EyeOff,
  LoaderCircle,
  Moon,
  ShieldCheck,
  Sun,
} from "lucide-react"
import { explain } from "@/services/auth"
import { useTheme } from "@/store/theme"

export function ThemeSwitch() {
  const { theme, toggle } = useTheme()
  return (
    <button
      type="button"
      className="lv-icon"
      onClick={toggle}
      aria-label={
        theme === "dark" ? "Switch to light theme" : "Switch to dark theme"
      }
    >
      {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
    </button>
  )
}

export function Brand() {
  return (
    <Link className="lv-brand" to="/">
      <img src="/vault.svg" alt="" width="34" height="34" /> LifeVault
    </Link>
  )
}

export function SecurityArt() {
  return (
    <div className="lv-art" aria-hidden="true">
      <span className="lv-orbit lv-orbit-one" />
      <span className="lv-orbit lv-orbit-two" />
      <div className="lv-art-center">
        <ShieldCheck size={82} strokeWidth={1.15} />
      </div>
      <span className="lv-spark lv-spark-one" />
      <span className="lv-spark lv-spark-two" />
    </div>
  )
}

export function AuthLayout({
  title,
  description,
  children,
}: {
  title: string
  description: string
  children: ReactNode
}) {
  return (
    <div className="lv-auth">
      <header className="lv-header">
        <Brand />
        <ThemeSwitch />
      </header>
      <main className="lv-auth-layout">
        <section className="lv-auth-story">
          <SecurityArt />
          <p className="lv-kicker">Your personal vault</p>
          <h2>
            Life, neatly
            <br />
            locked in.
          </h2>
          <p>
            Start with a verified account, protected sessions and an extra layer
            of security when you choose it.
          </p>
        </section>
        <section
          className="lv-panel lv-auth-panel"
          aria-labelledby="auth-title"
        >
          <Link className="lv-back" to="/">
            <ArrowLeft size={15} /> Back to LifeVault
          </Link>
          <h1 id="auth-title">{title}</h1>
          <p className="lv-muted">{description}</p>
          {children}
        </section>
      </main>
    </div>
  )
}

export function PasswordField({
  name,
  label,
  mode = "new-password",
  strength = false,
  required = true,
}: {
  name: string
  label: string
  mode?: "new-password" | "current-password"
  strength?: boolean
  required?: boolean
}) {
  const id = useId()
  const [show, setShow] = useState(false)
  const [value, setValue] = useState("")
  const score = !value
    ? 0
    : value.length < 15
      ? 1
      : value.length < 22
        ? 2
        : value.length < 32
          ? 3
          : 4
  return (
    <div className="lv-field">
      <label htmlFor={id}>{label}</label>
      <span className="lv-password">
        <input
          id={id}
          name={name}
          type={show ? "text" : "password"}
          autoComplete={mode}
          maxLength={128}
          minLength={strength ? 15 : undefined}
          required={required}
          onChange={
            strength ? (event) => setValue(event.target.value) : undefined
          }
          aria-describedby={strength ? id + "-strength" : undefined}
        />
        <button
          type="button"
          className="lv-reveal"
          aria-label={show ? "Hide password" : "Show password"}
          aria-pressed={show}
          onClick={() => setShow(!show)}
        >
          {show ? <EyeOff size={18} /> : <Eye size={18} />}
        </button>
      </span>
      {strength && (
        <span id={id + "-strength"} className="lv-strength">
          <span className="lv-meter" aria-hidden="true">
            {[1, 2, 3, 4].map((step) => (
              <i key={step} data-filled={step <= score} />
            ))}
          </span>
          {score < 2
            ? "Use at least 15 characters. A unique passphrase works well."
            : "Length check passed. Keep this passphrase unique."}
        </span>
      )}
    </div>
  )
}

export function Field({
  name,
  label,
  type = "text",
  autoComplete,
  required = true,
  defaultValue,
}: {
  name: string
  label: string
  type?: string
  autoComplete?: string
  required?: boolean
  defaultValue?: string
}) {
  return (
    <label className="lv-field">
      {label}
      <input
        name={name}
        type={type}
        autoComplete={autoComplete}
        required={required}
        defaultValue={defaultValue}
      />
    </label>
  )
}

export function Submit({
  children,
  busy,
}: {
  children: ReactNode
  busy: boolean
}) {
  return (
    <button
      type="submit"
      className="lv-primary"
      disabled={busy}
      aria-busy={busy}
    >
      {busy && <LoaderCircle size={17} className="lv-spin" />}
      {children}
    </button>
  )
}

export function Notice({
  text,
  kind = "error",
}: {
  text?: string
  kind?: "error" | "success"
}) {
  return text ? (
    <p
      className="lv-notice"
      data-kind={kind}
      role={kind === "error" ? "alert" : "status"}
    >
      {text}
    </p>
  ) : null
}

export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [success, setSuccess] = useState("")
  const run = useCallback(async (action: () => Promise<void>) => {
    setBusy(true)
    setError("")
    setSuccess("")
    try {
      await action()
    } catch (err) {
      setError(explain(err))
    } finally {
      setBusy(false)
    }
  }, [])
  return { busy, error, success, setSuccess, run }
}

export function formValues(event: FormEvent<HTMLFormElement>) {
  event.preventDefault()
  return Object.fromEntries(new FormData(event.currentTarget)) as Record<
    string,
    string
  >
}

export function CodeField({
  required = true,
  label = "Authenticator or recovery code",
}: {
  required?: boolean
  label?: string
}) {
  return (
    <label className="lv-field">
      {label}
      <input
        name="code"
        autoComplete="one-time-code"
        maxLength={64}
        required={required}
      />
    </label>
  )
}
