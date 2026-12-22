import { useEffect, useRef, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate, useOutletContext } from "react-router"
import { read, type Account, write } from "@/services/auth"
import { DashboardNotifications } from "@/features/reminders/notifications"
import { Suggestions } from "@/features/reminders/suggestions"
import {
  ActivityWidget,
  AgendaWidget,
  AssetsWidget,
  DocumentsWidget,
  FinanceWidget,
  InsuranceWidget,
  ScoreWidget,
  names,
  useDashboard,
  type Widget,
} from "./widgets"
import "@/features/finance/finance.css"
import "./dashboard.css"

const all = Object.keys(names) as Widget[]
type Layout = {
  order: Widget[]
  hidden: Widget[]
  density: "compact" | "comfortable"
  period: "week" | "month" | "year"
  currency: string
  sizes: Partial<Record<Widget, "standard" | "wide">>
}
const defaults: Layout = {
  order: all,
  hidden: [],
  density: "comfortable",
  period: "month",
  currency: "",
  sizes: {},
}
const templates = {
  complete: all,
  finance: ["finance", "insurance", "agenda", "notifications"],
  assets: ["assets", "documents", "insurance", "agenda"],
  productivity: ["agenda", "notifications", "activity", "organization"],
  minimal: ["agenda", "notifications"],
} as const
type Summary = {
  date: string
  hour: number
  timezone: string
  active_assets: number
  active_policies: number
  active_sessions: number
  recovery_codes_available: boolean
  verified: boolean
  upload_status: string
  key_recovery_verified: boolean
  live_ocr_enabled: boolean
}
const routes = {
  search: ["Universal record search", "/app/search"],
  analytics: ["Analytics studio", "/app/analytics"],
  reports: ["Report builder", "/app/reports"],
  asset: ["Add asset", "/app/assets/new"],
  warranty: ["Manage warranties", "/app/warranties"],
  insurance: ["Add insurance policy", "/app/insurance"],
  bill: ["Create bill or record a payment", "/app/bills"],
  subscription: ["Add subscription", "/app/subscriptions"],
  expense: ["Record expense", "/app/expenses"],
  budget: ["Create budget", "/app/budgets"],
  reminder: ["Create reminder", "/app/reminders/new"],
  deadline: ["Create financial deadline", "/app/deadlines"],
  vault: ["Open vault", "/app/vault"],
  ocr: ["Open document understanding", "/app/ocr"],
  security: ["Account security", "/app/security"],
  calendar: ["Universal calendar", "/app/reminders/calendar"],
  notifications: ["Notification settings", "/app/notifications/settings"],
} as const
const iso = (d: Date) => d.toISOString().slice(0, 10)
function dateRange(today: string, period: string) {
  const on = new Date(today + "T12:00:00Z")
  const start = new Date(on)
  if (period === "year") start.setUTCMonth(0, 1)
  else if (period === "week")
    start.setUTCDate(on.getUTCDate() - ((on.getUTCDay() + 6) % 7))
  else start.setUTCDate(1)
  return { start: iso(start), end: today }
}

function Palette() {
  const dialog = useRef<HTMLDialogElement>(null)
  const navigate = useNavigate()
  const [search, setSearch] = useState("")
  const items = Object.values(routes).filter(([label]) =>
    label.toLowerCase().includes(search.toLowerCase()),
  )
  useEffect(() => {
    function toggle(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault()
        if (dialog.current?.open) dialog.current.close()
        else dialog.current?.showModal()
      }
    }
    window.addEventListener("keydown", toggle)
    return () => window.removeEventListener("keydown", toggle)
  }, [])
  return (
    <>
      <button onClick={() => dialog.current?.showModal()}>
        Quick navigation (Ctrl+K)
      </button>
      <dialog
        ref={dialog}
        aria-labelledby="lv-palette-title"
        className="finance-card lv-dashboard-dialog"
      >
        <h2 id="lv-palette-title">Quick navigation</h2>
        <label>
          Find a page
          <input
            autoFocus
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && items[0]) {
                e.preventDefault()
                dialog.current?.close()
                void navigate(items[0][1])
              }
            }}
          />
        </label>
        {items.length ? (
          <ul>
            {items.map(([label, path]) => (
              <li key={path}>
                <Link to={path} onClick={() => dialog.current?.close()}>
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p>No matching routes.</p>
        )}
        <button onClick={() => dialog.current?.close()}>Close</button>
      </dialog>
    </>
  )
}

export function DashboardPage() {
  const person = useOutletContext<Account>()
  const query = useDashboard<Summary>("summary")
  const preferences = useDashboard<Layout>("layout")
  const automation = useQuery({
    queryKey: ["private", "notifications", "operations"],
    staleTime: 30000,
    queryFn: ({ signal }) =>
      read<{ scheduler_lock_held: boolean; delivery_lock_held: boolean }>(
        "/notifications/operations",
        signal,
      ),
  })
  const cache = useQueryClient()
  const [privateView, setPrivate] = useState(false)
  const [override, setOverride] = useState<Layout>()
  const [selected, setSelected] = useState("")
  const [mode, setMode] = useState("")
  const [from, setFrom] = useState("")
  const [through, setThrough] = useState("")
  const layout = override ?? preferences.data ?? defaults
  const update = useMutation({
    mutationFn: (input: Layout) =>
      write<Layout>("/dashboard/layout", input, {
        authenticated: true,
        method: "PUT",
      }),
    onSuccess: (data) => {
      cache.setQueryData(["private", "dashboard", "layout"], data)
      setOverride(undefined)
    },
  })
  const local = query.data
  const today = local?.date ?? iso(new Date())
  const forecast = {
    start: today,
    end: iso(new Date(Date.parse(today + "T12:00:00Z") + 30 * 86400000)),
  }
  const range =
    mode === "custom"
      ? { start: from, end: through }
      : dateRange(today, mode || layout.period)
  const valid =
    !!range.start &&
    !!range.end &&
    range.start <= range.end &&
    Date.parse(range.end) - Date.parse(range.start) <= 730 * 86400000
  const move = (widget: Widget, step: number) => {
    const index = layout.order.indexOf(widget),
      target = index + step
    if (target < 0 || target >= layout.order.length) return
    const order = layout.order.slice()
    order.splice(index, 1)
    order.splice(target, 0, widget)
    setOverride({ ...layout, order })
  }
  const widgets = {
    documents: <DocumentsWidget />,
    assets: <AssetsWidget count={local?.active_assets} asOf={today} />,
    insurance: (
      <InsuranceWidget count={local?.active_policies} range={forecast} />
    ),
    finance: valid ? (
      <FinanceWidget
        range={range}
        currency={selected || layout.currency}
        select={setSelected}
      />
    ) : (
      <p role="alert">Choose a date range of up to 730 days.</p>
    ),
    agenda: <AgendaWidget today={today} />,
    notifications: <DashboardNotifications />,
    activity: <ActivityWidget />,
    organization: <ScoreWidget />,
  }
  const greeting = local
    ? local.hour < 12
      ? "Good morning"
      : local.hour < 18
        ? "Good afternoon"
        : "Good evening"
    : "Welcome"
  return (
    <section
      className="finance-page lv-dashboard"
      data-density={layout.density}
      data-privacy={privateView}
    >
      <header className="finance-card lv-dashboard-hero">
        <h1>
          {privateView
            ? "Welcome to LifeVault"
            : "Welcome, " + (person.display_name || "LifeVault member")}
        </h1>
        <p>
          {greeting}
          {local ? " ? " + local.date + " ? " + local.timezone : ""}
        </p>
        <div className="finance-controls">
          <Palette />
          <button
            onClick={() => setPrivate(!privateView)}
            aria-pressed={privateView}
          >
            {privateView
              ? "Show private dashboard details"
              : "Conceal dashboard details"}
          </button>
          <Link to="/app/profile">Profile settings</Link>
        </div>
      </header>
      <section className="finance-card">
        <h2>Account and infrastructure</h2>
        {query.isError && (
          <p role="alert">
            Security status unavailable.{" "}
            <button onClick={() => void query.refetch()}>Retry</button>
          </p>
        )}
        {query.isPending && (
          <p role="status">Loading account and infrastructure status</p>
        )}
        <p>
          Email {person.verified ? "verified" : "verification pending"} ?
          Two-factor {person.two_factor ? "enabled" : "available"}
        </p>
        {local && (
          <>
            <p>
              Recovery codes{" "}
              {local.recovery_codes_available ? "available" : "not available"}
            </p>
            <p>
              {local.active_sessions} active sessions ? Recovery receipt{" "}
              {local.key_recovery_verified ? "verified" : "unavailable"}
            </p>
            <p>
              Document uploads: {local.upload_status.replaceAll("_", " ")} ?
              Live OCR {local.live_ocr_enabled ? "enabled" : "disabled"}
            </p>
          </>
        )}
        {automation.data && (
          <p>
            Scheduler coordination{" "}
            {automation.data.scheduler_lock_held ? "active" : "offline"} ·
            Delivery worker coordination{" "}
            {automation.data.delivery_lock_held ? "active" : "offline"}
          </p>
        )}
        {automation.isError && <p>Worker status unavailable.</p>}
        <Link to="/app/security">Open security settings</Link>
      </section>
      {privateView ? (
        <section className="finance-card">
          <p>
            Dashboard details are concealed visually. Account access and
            encryption settings are unchanged.
          </p>
        </section>
      ) : (
        <>
          <Suggestions compact />
          <details className="finance-card">
            <summary>Quick actions</summary>
            <nav className="finance-nav" aria-label="Quick actions">
              {Object.values(routes).map(([label, path]) => (
                <Link key={path} to={path}>
                  {label}
                </Link>
              ))}
            </nav>
          </details>
          <details className="finance-card">
            <summary>Customize dashboard</summary>
            {preferences.error && (
              <p role="alert">
                Saved layout unavailable.{" "}
                <button onClick={() => void preferences.refetch()}>
                  Retry
                </button>
              </p>
            )}
            <div className="finance-controls">
              <label>
                Layout preset
                <select
                  value=""
                  onChange={(e) => {
                    const chosen =
                      templates[e.target.value as keyof typeof templates]
                    if (chosen)
                      setOverride({
                        ...layout,
                        order: [
                          ...chosen,
                          ...all.filter(
                            (x) => !(chosen as readonly string[]).includes(x),
                          ),
                        ],
                        hidden: all.filter(
                          (x) => !(chosen as readonly string[]).includes(x),
                        ),
                      })
                  }}
                >
                  <option value="">Choose preset</option>
                  {Object.keys(templates).map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              <label>
                Density
                <select
                  value={layout.density}
                  onChange={(e) =>
                    setOverride({
                      ...layout,
                      density: e.target.value as Layout["density"],
                    })
                  }
                >
                  <option value="comfortable">Comfortable</option>
                  <option value="compact">Compact</option>
                </select>
              </label>
              <label>
                Default date range
                <select
                  value={layout.period}
                  onChange={(e) =>
                    setOverride({
                      ...layout,
                      period: e.target.value as Layout["period"],
                    })
                  }
                >
                  {["week", "month", "year"].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </label>
              <label>
                Preferred currency
                <input
                  value={layout.currency}
                  maxLength={3}
                  onChange={(e) =>
                    setOverride({
                      ...layout,
                      currency: e.target.value
                        .toUpperCase()
                        .replace(/[^A-Z]/g, ""),
                    })
                  }
                />
              </label>
            </div>
            <ol>
              {layout.order.map((item, index) => (
                <li key={item}>
                  <label>
                    <input
                      type="checkbox"
                      checked={!layout.hidden.includes(item)}
                      onChange={(e) =>
                        setOverride({
                          ...layout,
                          hidden: e.target.checked
                            ? layout.hidden.filter((x) => x !== item)
                            : [...layout.hidden, item],
                        })
                      }
                    />
                    {names[item]}
                  </label>
                  <button
                    aria-label={"Move " + names[item] + " up"}
                    disabled={index === 0}
                    onClick={() => move(item, -1)}
                  >
                    Up
                  </button>
                  <button
                    aria-label={"Move " + names[item] + " down"}
                    disabled={index === layout.order.length - 1}
                    onClick={() => move(item, 1)}
                  >
                    Down
                  </button>
                  <label>
                    Size
                    <select
                      value={layout.sizes[item] ?? "standard"}
                      onChange={(e) =>
                        setOverride({
                          ...layout,
                          sizes: {
                            ...layout.sizes,
                            [item]: e.target.value as "standard" | "wide",
                          },
                        })
                      }
                    >
                      <option>standard</option>
                      <option>wide</option>
                    </select>
                  </label>
                </li>
              ))}
            </ol>
            <button
              disabled={update.isPending}
              onClick={() => update.mutate(layout)}
            >
              Save layout
            </button>{" "}
            <button
              disabled={update.isPending}
              onClick={() => update.mutate(defaults)}
            >
              Restore defaults
            </button>
            {update.isSuccess && <p role="status">Layout saved.</p>}
            {update.isError && <p role="alert">Layout could not be saved.</p>}
          </details>
          <div className="finance-card finance-controls">
            <label>
              Finance date range
              <select
                value={mode || layout.period}
                onChange={(e) => setMode(e.target.value)}
              >
                {["week", "month", "year", "custom"].map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </select>
            </label>
            {mode === "custom" && (
              <>
                <label>
                  From
                  <input
                    type="date"
                    value={from}
                    onChange={(e) => setFrom(e.target.value)}
                  />
                </label>
                <label>
                  Through
                  <input
                    type="date"
                    value={through}
                    onChange={(e) => setThrough(e.target.value)}
                  />
                </label>
              </>
            )}
          </div>
          <div className="lv-dashboard-grid">
            {layout.order
              .filter((item) => !layout.hidden.includes(item))
              .map((item) => (
                <section
                  className="finance-card lv-dashboard-widget"
                  data-size={layout.sizes[item] ?? "standard"}
                  key={item}
                >
                  <h2>{names[item]}</h2>
                  {widgets[item]}
                </section>
              ))}
          </div>
        </>
      )}
    </section>
  )
}
