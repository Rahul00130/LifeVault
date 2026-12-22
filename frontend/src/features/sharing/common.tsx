import { useRef, useState } from "react"
import type { ReactNode } from "react"
import { useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router"
import { explain } from "@/services/auth"

import "./sharing.css"

export function useSharingAction() {
  const cache = useQueryClient()
  const running = useRef(false)

  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")

  async function run(
    action: () => Promise<unknown>,
    success: string,
  ) {
    if (running.current) return

    running.current = true
    setBusy(true)
    setError("")
    setNotice("")

    try {
      await action()

      await cache.invalidateQueries({
        queryKey: ["private", "sharing"],
      })

      setNotice(success)
    } catch (failure) {
      setError(explain(failure))
    } finally {
      running.current = false
      setBusy(false)
    }
  }

  return { busy, error, notice, run }
}

export function Workspace({
  title,
  description,
  children,
}: {
  title: string
  description: string
  children: ReactNode
}) {
  return (
    <section className="lv-sharing">
      <Link to="/app/sharing">
        Back to Family &amp; Sharing
      </Link>

      <header className="lv-sharing-hero">
        <span className="lv-sharing-eyebrow">
          PRIVATE WORKSPACE
        </span>
        <h1>{title}</h1>
        <p>{description}</p>
      </header>

      {children}
    </section>
  )
}

export function Feedback({
  error,
  notice,
}: {
  error?: string
  notice?: string
}) {
  return (
    <>
      {error && (
        <p className="lv-sharing-error" role="alert">
          {error}
        </p>
      )}

      {notice && (
        <p className="lv-sharing-notice" role="status">
          {notice}
        </p>
      )}
    </>
  )
}

export function Status({ value }: { value: string }) {
  return (
    <span
      className="lv-sharing-status"
      data-status={value}
    >
      {value}
    </span>
  )
}

export function formatDate(value: string | null) {
  if (!value) return "Not specified"

  const date = new Date(value)

  return Number.isNaN(date.getTime())
    ? "Unavailable"
    : date.toLocaleString()
}

export function Pagination({
  offset,
  limit,
  count,
  onChange,
  disabled = false,
}: {
  offset: number
  limit: number
  count: number
  onChange: (offset: number) => void
  disabled?: boolean
}) {
  return (
    <nav
      className="lv-sharing-actions"
      aria-label="Results pagination"
    >
      <button
        type="button"
        className="lv-secondary"
        disabled={disabled || offset === 0}
        onClick={() =>
          onChange(Math.max(0, offset - limit))
        }
      >
        Previous
      </button>

      <span>
        Page {Math.floor(offset / limit) + 1}
      </span>

      <button
        type="button"
        className="lv-secondary"
        disabled={
          disabled ||
          count < limit ||
          offset + limit > 10000
        }
        onClick={() => onChange(offset + limit)}
      >
        Next
      </button>
    </nav>
  )
}
