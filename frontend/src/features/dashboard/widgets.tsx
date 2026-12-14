import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "react-router"

import {
  CalendarGrid,
  type FinanceEvent,
} from "@/features/finance/calendar-grid"
import { read, write } from "@/services/auth"
import { lazy, Suspense, useState, type ReactNode } from "react"

export const names = {
  documents: "Document vault",
  assets: "Assets and warranties",
  insurance: "Insurance",
  finance: "Finance and budgets",
  agenda: "Calendar and agenda",
  notifications: "Notifications",
  activity: "Recent activity",
  organization: "Organization score",
}
export type Widget = keyof typeof names
export type Range = { start: string; end: string }
const SpendingChart = lazy(() => import("./spending-chart"))
const prefix = ["private", "dashboard"]
// Reserve database pool capacity for session and notification traffic.
const dashboardLanes = [Promise.resolve(), Promise.resolve()]
let nextDashboardLane = 0

function readWidget<T>(path: string, signal: AbortSignal): Promise<T> {
  const lane = nextDashboardLane
  nextDashboardLane = (nextDashboardLane + 1) % dashboardLanes.length
  const result = (dashboardLanes[lane] ?? Promise.resolve()).then(() => {
    signal.throwIfAborted()
    return read<T>("/dashboard/" + path, signal)
  })
  dashboardLanes[lane] = result.then(
    () => undefined,
    () => undefined,
  )
  return result
}

export function useDashboard<T>(path: string) {
  return useQuery({
    queryKey: [...prefix, path],
    queryFn: ({ signal }) => readWidget<T>(path, signal),
    staleTime: 30000,
  })
}
function Panel<T>({
  path,
  children,
}: {
  path: string
  children: (value: T) => ReactNode
}) {
  const query = useDashboard<T>(path)
  if (query.isPending) return <p role="status">Loading widget?</p>
  if (query.isError)
    return (
      <p role="alert">
        Widget data unavailable.{" "}
        <button onClick={() => void query.refetch()}>Retry</button>
      </p>
    )
  return children(query.data)
}
type Documents = {
  documents: number
  favourites: number
  used: number
  quota: number
  categories: { name: string; count: number }[]
  recent: { id: string; title: string }[]
  expiry: { id: string; title: string; expires_on: string }[]
}
export function DocumentsWidget() {
  return (
    <Panel<Documents> path="documents">
      {(d) => (
        <>
          <p>
            <strong>{d.documents}</strong> active documents ? {d.favourites}{" "}
            favourites
          </p>
          <p>
            {(d.used / 1048576).toFixed(2)} MiB of{" "}
            {(d.quota / 1048576).toFixed(0)} MiB ciphertext quota
          </p>
          <meter
            aria-label="Ciphertext storage quota"
            min={0}
            max={d.quota}
            value={Math.min(d.used, d.quota)}
          />
          {d.categories.length > 0 && (
            <ul>
              {d.categories.map((c) => (
                <li key={c.name}>
                  {c.name}
                  <strong>{c.count}</strong>
                </li>
              ))}
            </ul>
          )}
          <h3>Recent documents</h3>
          {d.recent.length ? (
            <ul>
              {d.recent.map((r) => (
                <li key={r.id}>
                  <Link to={"/app/vault/documents/" + r.id}>{r.title}</Link>
                </li>
              ))}
            </ul>
          ) : (
            <p>No active documents.</p>
          )}
          {d.expiry.length > 0 && (
            <>
              <h3>Confirmed expiry in 30 days</h3>
              <ul>
                {d.expiry.map((r) => (
                  <li key={r.id}>
                    <Link to={"/app/vault/documents/" + r.id}>{r.title}</Link>
                    <time>{r.expires_on}</time>
                  </li>
                ))}
              </ul>
            </>
          )}
          <Link to="/app/vault">Open document vault</Link>
        </>
      )}
    </Panel>
  )
}
type Warranty = {
  id: string
  asset_id: string
  asset_name: string
  status: string
  expires_on: string | null
}
type Assets = {
  warranties: {
    items: Warranty[]
    counts: Record<string, number>
    without_warranty: number
    truncated: boolean
  }
  maintenance: {
    items: {
      id: string
      asset_id: string
      asset_name: string
      due_on?: string
      status: string
    }[]
  }
  finances: { currencies: Record<string, { purchase: string }> }
  categories: { id: string | null; label: string; count: number }[]
}
export function AssetsWidget({
  count,
  asOf,
}: {
  count?: number
  asOf: string
}) {
  const [window, setWindow] = useState("30")
  return (
    <Panel<Assets> path="assets">
      {(d) => {
        const date = Date.parse(asOf + "T00:00:00Z")
        const items = d.warranties.items.filter((w) => {
          if (window === "expired") return w.status === "expired"
          if (window === "unknown")
            return !w.expires_on && w.status !== "lifetime"
          if (window === "lifetime") return w.status === "lifetime"
          return (
            !!w.expires_on &&
            w.status !== "cancelled" &&
            Date.parse(w.expires_on) >= date &&
            Date.parse(w.expires_on) <= date + Number(window) * 86400000
          )
        })
        return (
          <>
            <p>
              {count === undefined
                ? "Asset count unavailable"
                : count + " registered assets"}
            </p>
            <p>
              {Object.entries(d.warranties.counts)
                .map(
                  ([kind, total]) => kind.replaceAll("_", " ") + ": " + total,
                )
                .join(" ? ") || "No recorded warranties."}
            </p>
            {Object.keys(d.warranties.counts).length > 0 && (
              <details>
                <summary>Warranty coverage distribution</summary>
                <ul>
                  {Object.entries(d.warranties.counts).map(
                    ([status, total]) => (
                      <li key={status}>
                        <span>
                          {status.replaceAll("_", " ")}: {total}
                        </span>
                        <meter
                          aria-label={status.replaceAll("_", " ")}
                          min={0}
                          max={d.warranties.items.length}
                          value={total}
                        />
                      </li>
                    ),
                  )}
                </ul>
              </details>
            )}
            {Object.entries(d.finances.currencies).map(([code, amount]) => (
              <p key={code}>
                {code} {amount.purchase} recorded purchase value
              </p>
            ))}
            {d.categories.length > 0 && (
              <details>
                <summary>Asset category distribution</summary>
                <ul>
                  {d.categories.map((category) => (
                    <li key={category.id ?? "uncategorized"}>
                      {category.label} <strong>{category.count}</strong>
                    </li>
                  ))}
                </ul>
              </details>
            )}
            <label>
              Warranty expiry radar
              <select
                value={window}
                onChange={(e) => setWindow(e.target.value)}
              >
                {["7", "30", "90", "expired", "unknown", "lifetime"].map(
                  (value) => (
                    <option key={value} value={value}>
                      {Number(value) ? "Next " + value + " days" : value}
                    </option>
                  ),
                )}
              </select>
            </label>
            {items.length ? (
              <ul>
                {items.slice(0, 8).map((w) => (
                  <li key={w.id}>
                    <Link to={"/app/assets/" + w.asset_id}>{w.asset_name}</Link>
                    <span>{w.expires_on || w.status}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p>No warranties in this filter.</p>
            )}
            {d.warranties.truncated && (
              <p>
                Warranty summary is limited to the available reporting window.
              </p>
            )}
            <h3>Maintenance</h3>
            <ul>
              {d.maintenance.items
                .filter((r) => r.due_on)
                .slice(0, 5)
                .map((r) => (
                  <li key={r.id}>
                    <Link to={"/app/assets/" + r.asset_id}>{r.asset_name}</Link>
                    <span>
                      {r.due_on} ? {r.status}
                    </span>
                  </li>
                ))}
            </ul>
            <Link to="/app/assets">Open assets</Link>
          </>
        )
      }}
    </Panel>
  )
}
export type Agenda = {
  occurrences: {
    items: {
      id: string
      on: string
      title: string
      status: string
      module: string
      kind: string
      priority: string
      link: string
    }[]
    truncated: boolean
  }
  commitments: { entries: FinanceEvent[]; truncated: boolean }
  insurance: { pending_claims: number; period_premiums: Record<string, string> }
}
export function InsuranceWidget({
  count,
  range,
}: {
  count?: number
  range: Range
}) {
  return (
    <Panel<Agenda> path={"agenda?" + new URLSearchParams(range)}>
      {(d) => (
        <>
          <p>
            {count === undefined
              ? "Policy count unavailable"
              : count + " active policies"}
          </p>
          <p>{d.insurance.pending_claims} claims awaiting a decision</p>
          <ul>
            {d.commitments.entries
              .filter((e) => e.type === "insurance" || e.type === "claims")
              .slice(0, 8)
              .map((e) => (
                <li key={e.id + e.event}>
                  <Link
                    to={
                      e.type === "claims"
                        ? "/app/insurance/claims"
                        : "/app/insurance/" + e.id
                    }
                  >
                    {e.title}
                  </Link>
                  <span>
                    {e.on} ? {e.event.replaceAll("_", " ")}
                  </span>
                </li>
              ))}
          </ul>
          {Object.entries(d.insurance.period_premiums).map(([code, amount]) => (
            <p key={code}>
              Recorded premiums in this period · {code} {amount}
            </p>
          ))}
          <Link to="/app/insurance">Open insurance</Link>{" "}
          <Link to="/app/insurance/claims">Insurance claims</Link>
        </>
      )}
    </Panel>
  )
}
type Finance = {
  cash: Record<
    string,
    {
      gross: string
      credits: string
      premiums: string
      assets: string
      subscriptions: string
    }
  >
  category_labels: Record<string, string>
  commitments: Record<string, string>
  commitments_truncated: boolean
  actual: Record<string, string>
  outstanding_bills: Record<string, string>
  subscription_monthly_estimate: Record<string, string>
  daily: { on: string; currency: string; amount: string }[]
  categories: { currency: string; category_id: string; amount: string }[]
  budgets: {
    id: string
    title: string
    currency: string
    spent: string
    percent: string | null
    category_id: string | null
    remaining: string
    thresholds_reached: number[]
  }[]
  subscriptions: {
    active_count: number
    truncated: boolean
    currencies: Record<string, Record<string, string>>
  }
}
export function FinanceWidget({
  range,
  currency,
  select,
}: {
  range: Range
  currency: string
  select: (code: string) => void
}) {
  return (
    <Panel<Finance> path={"finance?" + new URLSearchParams(range)}>
      {(d) => {
        const codes = [
          ...new Set([
            ...Object.keys(d.cash),
            ...Object.keys(d.commitments),
            ...Object.keys(d.outstanding_bills),
            ...Object.keys(d.subscription_monthly_estimate),
            ...d.budgets.map((b) => b.currency),
          ]),
        ].sort()
        const selected = codes.includes(currency) ? currency : codes[0]
        const daily = d.daily.filter((row) => row.currency === selected)
        if (!selected)
          return (
            <p>
              No cash postings, commitments or budgets in this view.{" "}
              <Link to="/app/finance">Open finance</Link>
            </p>
          )
        const cash = d.cash[selected]
        const budgets = d.budgets.filter(
          (budget) => budget.currency === selected,
        )
        const comparisons = {
          "Actual payments and expected commitments": [
            ...(cash
              ? [
                  {
                    label: "Recorded gross expenses",
                    amount: Number(cash.gross),
                  },
                ]
              : []),
            ...(!d.commitments_truncated && d.commitments[selected]
              ? [
                  {
                    label: "Expected commitments",
                    amount: Number(d.commitments[selected]),
                  },
                ]
              : []),
          ],
          "Net spending by category": d.categories
            .filter((row) => row.currency === selected)
            .map((row) => ({
              label: d.category_labels[row.category_id] ?? "Other",
              amount: Number(row.amount),
            })),
          "Subscription, asset and insurance expenditure": cash
            ? [
                { label: "Subscriptions", amount: Number(cash.subscriptions) },
                { label: "Asset-related", amount: Number(cash.assets) },
                { label: "Insurance premiums", amount: Number(cash.premiums) },
              ]
            : [],
        }
        return (
          <>
            <label>
              Currency
              <select value={selected} onChange={(e) => select(e.target.value)}>
                {codes.map((code) => (
                  <option key={code}>{code}</option>
                ))}
              </select>
            </label>
            <dl className="finance-controls">
              {[
                ["Gross expenditure", d.cash[selected]?.gross],
                ["Refunds and reimbursements", d.cash[selected]?.credits],
                ["Net expenditure", d.actual[selected]],
                ["Outstanding bills", d.outstanding_bills[selected]],
                [
                  "Estimated monthly subscriptions",
                  d.subscription_monthly_estimate[selected],
                ],
                ["Recorded premiums", d.cash[selected]?.premiums],
                ["Asset-related expenditure", d.cash[selected]?.assets],
              ].map(([label, value]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>
                    <strong>
                      {selected} {value ?? "0"}
                    </strong>
                  </dd>
                </div>
              ))}
            </dl>
            {(daily.length > 0 || !!d.commitments[selected]) && (
              <>
                <h3>Spending trend</h3>
                <Suspense fallback={<p role="status">Loading chart</p>}>
                  <SpendingChart
                    daily={daily}
                    cash={cash}
                    comparisons={comparisons}
                    currency={selected}
                  />
                </Suspense>
              </>
            )}
            <h3>Subscriptions</h3>
            <p>
              {d.subscriptions.active_count} active subscriptions
              {d.subscriptions.truncated ? " in the reporting window" : ""}
            </p>
            <dl>
              {[
                ["Monthly commitment estimate", "monthly"],
                ["Annualized commitment estimate", "annual"],
                ["Upcoming renewals in 30 days", "upcoming_renewals"],
                ["Recorded subscription payments this year", "actual_annual"],
              ].map(([label, metric]) => {
                const amount =
                  metric && d.subscriptions.currencies[selected]?.[metric]
                return amount ? (
                  <div key={metric}>
                    <dt>{label}</dt>
                    <dd>
                      {selected} {amount}
                    </dd>
                  </div>
                ) : null
              })}
            </dl>
            {d.commitments_truncated && (
              <p>Expected commitments exceed the reporting limit.</p>
            )}
            <h3>Budget utilization</h3>
            {!budgets.length && (
              <p>No budgets in this currency and date range.</p>
            )}
            <ul>
              {budgets.map((b) => (
                <li key={b.id}>
                  <Link to={"/app/budgets/" + b.id}>{b.title}</Link>
                  <span>
                    {b.category_id
                      ? (d.category_labels[b.category_id] ?? "Category budget")
                      : "Overall budget"}
                  </span>
                  {b.percent !== null && (
                    <div>
                      <meter
                        min={0}
                        max={100}
                        value={Math.min(100, Math.max(0, Number(b.percent)))}
                        aria-label={b.title + " utilization"}
                      />
                      <span>{Number(b.percent).toFixed(1)}%</span>
                    </div>
                  )}
                  <span>
                    {b.spent} spent ? {b.remaining} remaining
                    {b.thresholds_reached.length
                      ? " ? " +
                        b.thresholds_reached.join("%, ") +
                        "% warning reached"
                      : ""}
                  </span>
                </li>
              ))}
            </ul>
            <Link to="/app/finance/analytics">Explore finance analytics</Link>
          </>
        )
      }}
    </Panel>
  )
}
const dateString = (value: Date) =>
  [
    value.getFullYear(),
    String(value.getMonth() + 1).padStart(2, "0"),
    String(value.getDate()).padStart(2, "0"),
  ].join("-")
export function AgendaWidget({ today }: { today: string }) {
  const [month, setMonth] = useState(() => new Date(today + "T12:00:00"))
  const [selected, setSelected] = useState(today)
  const [module, setModule] = useState("")
  const [priority, setPriority] = useState("")
  const [showUpcoming, setShowUpcoming] = useState(false)
  const cache = useQueryClient()
  const update = useMutation({
    mutationFn: ({
      id,
      action,
      until,
    }: {
      id: string
      action: string
      until?: string
    }) =>
      write(
        "/reminder-occurrences/" + id + "/action",
        { action, until },
        { authenticated: true },
      ),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: prefix })
      await cache.invalidateQueries({ queryKey: ["private", "reminders"] })
    },
  })
  const start = dateString(new Date(month.getFullYear(), month.getMonth(), 1))
  const end = dateString(new Date(month.getFullYear(), month.getMonth() + 1, 0))
  const current = selected.startsWith(start.slice(0, 7)) ? selected : start
  return (
    <Panel<Agenda> path={"agenda?" + new URLSearchParams({ start, end })}>
      {(d) => {
        const pending = d.occurrences.items.filter(
          (r) => !["cancelled", "dismissed"].includes(r.status),
        )
        const distinct = new Map<string, FinanceEvent>()
        for (const e of d.commitments.entries)
          distinct.set(e.id + e.event + e.on, e)
        for (const r of pending)
          if (r.module === "personal")
            distinct.set(r.id + r.on, {
              id: r.id,
              on: r.on,
              type: "personal",
              event: "reminder",
              title: r.title,
              status: r.status,
              currency: "",
              amount: "",
              link: r.link,
            })
        const grid = [...distinct.values()].filter(
          (e) => !module || e.type === module,
        )
        return (
          <>
            <div className="finance-controls">
              <button
                onClick={() =>
                  setMonth(
                    new Date(month.getFullYear(), month.getMonth() - 1, 1),
                  )
                }
              >
                Previous month
              </button>
              <button
                onClick={() => {
                  setMonth(new Date(today + "T12:00:00"))
                  setSelected(today)
                }}
              >
                Today
              </button>
              <button
                onClick={() =>
                  setMonth(
                    new Date(month.getFullYear(), month.getMonth() + 1, 1),
                  )
                }
              >
                Next month
              </button>
              <label>
                Calendar source
                <select
                  value={module}
                  onChange={(e) => setModule(e.target.value)}
                >
                  <option value="">All sources</option>
                  {[...new Set([...distinct.values()].map((e) => e.type))].map(
                    (key) => (
                      <option key={key}>{key}</option>
                    ),
                  )}
                </select>
              </label>
            </div>
            <CalendarGrid
              start={start}
              selected={selected}
              choose={setSelected}
              events={grid}
            />
            <details
              onToggle={(event) => setShowUpcoming(event.currentTarget.open)}
            >
              <summary>Upcoming responsibilities</summary>
              {showUpcoming && <UpcomingResponsibilities today={today} />}
            </details>
            <h3>Scheduled reminders</h3>
            <label>
              Reminder priority
              <select
                value={priority}
                onChange={(event) => setPriority(event.target.value)}
              >
                <option value="">All priorities</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </select>
            </label>
            <ul>
              {pending
                .filter(
                  (r) =>
                    r.on === current &&
                    (!priority || r.priority === priority) &&
                    (!module || r.module === module),
                )
                .slice(0, 8)
                .map((r) => (
                  <li key={r.id}>
                    <Link to={r.link}>{r.title}</Link>
                    <span>{r.status}</span>
                    {["scheduled", "due", "overdue", "snoozed"].includes(
                      r.status,
                    ) && (
                      <>
                        <button
                          disabled={update.isPending}
                          onClick={() =>
                            update.mutate({ id: r.id, action: "complete" })
                          }
                        >
                          Complete reminder
                        </button>
                        <button
                          disabled={update.isPending}
                          onClick={() =>
                            update.mutate({
                              id: r.id,
                              action: "snooze",
                              until: new Date(
                                Date.now() + 30 * 60000,
                              ).toISOString(),
                            })
                          }
                        >
                          Snooze 30 min
                        </button>
                      </>
                    )}
                  </li>
                ))}
            </ul>
            {update.isError && (
              <p role="alert">Could not update this reminder.</p>
            )}
            {(d.occurrences.truncated || d.commitments.truncated) && (
              <p>Some items exceed the reporting limit.</p>
            )}
            <Link to="/app/reminders/calendar">Open universal calendar</Link>
          </>
        )
      }}
    </Panel>
  )
}

function UpcomingResponsibilities({ today }: { today: string }) {
  const [period, setPeriod] = useState("7")
  const [source, setSource] = useState("")
  const [status, setStatus] = useState("open")
  const [priority, setPriority] = useState("")
  const [from, setFrom] = useState(today)
  const [through, setThrough] = useState(today)
  const start = new Date(today + "T12:00:00")
  if (period === "tomorrow") start.setDate(start.getDate() + 1)
  const end = new Date(start)
  if (period !== "tomorrow" && period !== "custom")
    end.setDate(end.getDate() + Number(period) - 1)
  const range =
    period === "custom"
      ? { start: from, end: through }
      : { start: dateString(start), end: dateString(end) }
  const valid =
    range.start &&
    range.end &&
    range.start <= range.end &&
    Date.parse(range.end) - Date.parse(range.start) <= 90 * 86400000
  const statuses = [
    "open",
    "overdue",
    "completed",
    "all",
    "scheduled",
    "active",
    "pending",
    "partial",
    "snoozed",
    "cancelled",
  ]
  return (
    <>
      <div className="finance-controls">
        <label>
          Responsibility range
          <select
            value={period}
            onChange={(event) => setPeriod(event.target.value)}
          >
            <option value="1">Today</option>
            <option value="tomorrow">Tomorrow</option>
            {[7, 15, 30, 90].map((days) => (
              <option key={days} value={days}>
                Next {days} days
              </option>
            ))}
            <option value="custom">Custom range</option>
          </select>
        </label>
        {period === "custom" && (
          <>
            <label>
              Responsibility start{" "}
              <input
                type="date"
                value={from}
                onChange={(event) => setFrom(event.target.value)}
              />
            </label>
            <label>
              Responsibility end{" "}
              <input
                type="date"
                value={through}
                onChange={(event) => setThrough(event.target.value)}
              />
            </label>
          </>
        )}
        <label>
          Responsibility source
          <select
            value={source}
            onChange={(event) => setSource(event.target.value)}
          >
            <option value="">All sources</option>
            {[
              "assets",
              "bills",
              "claims",
              "deadlines",
              "documents",
              "finance",
              "insurance",
              "personal",
              "subscriptions",
            ].map((module) => (
              <option key={module}>{module}</option>
            ))}
          </select>
        </label>
        <label>
          Lifecycle status{" "}
          <select
            value={status}
            onChange={(event) => {
              const next = event.target.value
              setStatus(next)
              if (
                period !== "custom" &&
                (next === "overdue" || next === "completed")
              ) {
                const previous = new Date(today + "T12:00:00")
                previous.setDate(previous.getDate() - 30)
                setFrom(dateString(previous))
                setThrough(today)
                setPeriod("custom")
              }
            }}
          >
            {statuses.map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>
        <label>
          Responsibility priority{" "}
          <select
            value={priority}
            onChange={(event) => setPriority(event.target.value)}
          >
            <option value="">All priorities</option>
            <option value="normal">Normal</option>
            <option value="high">High</option>
            <option value="urgent">Urgent</option>
          </select>
        </label>
      </div>
      {!valid ? (
        <p role="alert">Choose a date range of up to 91 calendar days.</p>
      ) : (
        <Panel<Agenda> path={"agenda?" + new URLSearchParams(range)}>
          {({ commitments, occurrences }) => {
            const closed = new Set([
              "cancelled",
              "paid",
              "overpaid",
              "settled",
              "rejected",
              "archived",
              "completed",
              "expired",
              "paused",
              "dismissed",
            ])
            const settled = new Set([
              "paid",
              "overpaid",
              "settled",
              "completed",
            ])
            const matches = (value: string, on: string) =>
              status === "all" ||
              (status === "open"
                ? !closed.has(value)
                : status === "completed"
                  ? settled.has(value)
                  : status === "overdue"
                    ? value === "overdue" || (on < today && !closed.has(value))
                    : status === value)
            const entries = [
              ...new Map(
                commitments.entries.map((entry) => [
                  entry.type +
                    ":" +
                    entry.id +
                    ":" +
                    entry.event +
                    ":" +
                    entry.on,
                  entry,
                ]),
              ).values(),
            ]
            const deadlines = entries.filter(
              (entry) =>
                !priority &&
                (!source ||
                  entry.type === source ||
                  (source === "finance" &&
                    [
                      "bills",
                      "claims",
                      "deadlines",
                      "insurance",
                      "subscriptions",
                    ].includes(entry.type))) &&
                matches(entry.status, entry.on),
            )
            const financeKind: Record<string, string> = {
              bills: "bill_",
              claims: "insurance_claim",
              deadlines: "custom_",
              insurance: "insurance_",
              subscriptions: "subscription_",
            }
            const reminders = occurrences.items.filter(
              (entry) =>
                (!source ||
                  entry.module === source ||
                  (entry.module === "finance" &&
                    ((source === "bills" && entry.kind === "recurring_bill") ||
                      (!!financeKind[source] &&
                        entry.kind.startsWith(financeKind[source]) &&
                        (source !== "insurance" ||
                          !entry.kind.startsWith("insurance_claim")))))) &&
                (!priority || entry.priority === priority) &&
                matches(entry.status, entry.on),
            )
            return (
              <>
                <h3>Source deadlines</h3>
                {deadlines.length ? (
                  <ul>
                    {deadlines.map((entry) => (
                      <li key={entry.id + entry.event + entry.on}>
                        <Link
                          to={
                            entry.link ?? "/app/" + entry.type + "/" + entry.id
                          }
                        >
                          {entry.title}
                        </Link>
                        <span>
                          {entry.on} ? {entry.event.replaceAll("_", " ")} ?{" "}
                          {entry.status}
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p>No matching source deadlines.</p>
                )}
                {priority && <p>Priority applies to scheduled reminders.</p>}
                <h3>Reminder occurrences</h3>
                {reminders.length ? (
                  <ul>
                    {reminders.map((entry) => (
                      <li key={entry.id}>
                        <Link to={entry.link}>{entry.title}</Link>
                        <span>
                          {entry.on} ? {entry.priority} ? {entry.status}
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p>No matching reminder occurrences.</p>
                )}
                {(commitments.truncated || occurrences.truncated) && (
                  <p>Some items exceed the reporting limit.</p>
                )}
              </>
            )
          }}
        </Panel>
      )}
    </>
  )
}
type Event = {
  id: string
  module: string
  event: string
  at: string
  automated: boolean
}
export function ActivityWidget() {
  const [offset, setOffset] = useState(0)
  const [module, setModule] = useState("")
  return (
    <Panel<{ items: Event[]; more: boolean }>
      path={
        "activity?" + new URLSearchParams({ offset: String(offset), module })
      }
    >
      {(d) => (
        <>
          <label>
            Activity source
            <select
              value={module}
              onChange={(e) => {
                setModule(e.target.value)
                setOffset(0)
              }}
            >
              <option value="">All sources</option>
              {[
                "document",
                "asset",
                "finance",
                "reminder",
                "account",
                "auth",
                "session",
                "user",
              ].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </label>
          {d.items.length ? (
            <ul>
              {d.items.map((x) => (
                <li key={x.id}>
                  {x.event.replaceAll("_", " ")}
                  <time>{new Date(x.at).toLocaleString()}</time>
                  <span>{x.automated ? "Automation" : x.module}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p>No matching account activity.</p>
          )}
          {offset > 0 && (
            <button onClick={() => setOffset(offset - 25)}>Previous</button>
          )}
          {d.more && (
            <button onClick={() => setOffset(offset + 25)}>Next</button>
          )}
        </>
      )}
    </Panel>
  )
}
export function ScoreWidget() {
  const cache = useQueryClient()
  const preference = useDashboard<{ dismissed: string[] }>("insights")
  const change = useMutation({
    mutationFn: ({ id, dismissed }: { id: string; dismissed: boolean }) =>
      write<{ dismissed: string[] }>(
        "/dashboard/insights/" + encodeURIComponent(id),
        { dismissed },
        {
          authenticated: true,
          method: "PUT",
        },
      ),
    onSuccess: (data) => cache.setQueryData([...prefix, "insights"], data),
  })
  const organization = useDashboard<{
    factors: { label: string; complete: number; total: number; link: string }[]
    insights: { id: string; title: string; reason: string; link: string }[]
    truncated: boolean
  }>("organization")
  const dismissed = preference.data?.dismissed ?? []
  const documents = useDashboard<Documents>("documents")
  const assets = useDashboard<Assets>("assets")
  if (!documents.data || !assets.data)
    return (
      <p>
        Organization score unavailable while its sources load or are
        unavailable.
      </p>
    )
  const factors: {
    label: string
    value: number
    link: string
    evidence?: string
  }[] = (organization.data?.factors ?? []).map((item) => ({
    ...item,
    value: item.complete / item.total,
    evidence: item.complete + " of " + item.total,
  }))

  const d = documents.data
  const a = assets.data.warranties
  if (d.documents > 0)
    factors.push({
      label: "Document categorization",
      value:
        d.categories
          .filter((x) => x.name !== "Uncategorised")
          .reduce((s, x) => s + x.count, 0) / d.documents,
      link: "/app/vault",
    })
  const applicableWarranties = new Set(
    a.items.filter((row) => row.status !== "cancelled").map((row) => row.asset_id),
  )
  const recordedWarrantyTerms = new Set(
    a.items.filter((row) => row.status !== "cancelled" && (row.expires_on || row.status === "lifetime"))
      .map((row) => row.asset_id),
  )
  const assetCount = assets.data.categories.reduce(
    (sum, group) => sum + group.count,
    0,
  )
  const categorizedAssets = assets.data.categories
    .filter((group) => group.id !== null)
    .reduce((sum, group) => sum + group.count, 0)
  if (assetCount > 0)
    factors.push({
      label: "Asset categorization",
      value: categorizedAssets / assetCount,
      link: "/app/assets",
    })
  if (applicableWarranties.size > 0 && !a.truncated)
    factors.push({
      label: "Recorded warranty terms",
      value: recordedWarrantyTerms.size / applicableWarranties.size,
      evidence: recordedWarrantyTerms.size + " of " + applicableWarranties.size,
      link: "/app/warranties",
    })
  const score = Math.round(
    (100 * factors.reduce((total, x) => total + x.value, 0)) / factors.length,
  )
  const insights = [
    ...(organization.data?.insights ?? []),
    ...d.expiry.map((row) => ({
      id: "document:" + row.id + ":" + row.expires_on,
      title: row.title,
      reason:
        "This document has an explicitly recorded expiry in the next 30 days.",
      link: "/app/vault/documents/" + row.id,
    })),
    ...a.items
      .filter((row) => row.status === "expiring_soon")
      .map((row) => ({
        id: "warranty:" + row.id + ":" + row.expires_on,
        title: row.asset_name,
        reason: "A recorded warranty is approaching expiry.",
        link: "/app/assets/" + row.asset_id,
      })),
  ]
  const visibleInsights = insights
    .filter((row) => !dismissed.includes(row.id))
    .slice(0, 6)
  const dismissedInsights = insights.filter((row) => dismissed.includes(row.id))
  return (
    <>
      {factors.length ? (
        <p>
          <strong>{score}/100</strong> organization completeness
        </p>
      ) : (
        <p>Insufficient applicable information for an organization score.</p>
      )}
      {organization.isError && (
        <p role="alert">
          Additional score factors unavailable.{" "}
          <button onClick={() => void organization.refetch()}>Retry</button>
        </p>
      )}
      {organization.data?.truncated && (
        <p>Some source conditions exceed the reporting limit.</p>
      )}
      <p>Each applicable factor has equal weight.</p>
      <ul>
        {factors.map((x) => (
          <li key={x.label}>
            <Link to={x.link}>{x.label}</Link>
            <strong>
              {Math.round(x.value * 100)}%
              {x.evidence && " (" + x.evidence + ")"}
            </strong>
          </li>
        ))}
      </ul>
      {visibleInsights.length > 0 && (
        <>
          <h3>Actionable insights</h3>
          <ul>
            {visibleInsights.map((row) => (
              <li key={row.id}>
                <div>
                  <Link to={row.link}>{row.title}</Link>
                  <p>{row.reason}</p>
                </div>
                <button
                  disabled={!preference.data || change.isPending}
                  onClick={() => change.mutate({ id: row.id, dismissed: true })}
                >
                  Dismiss
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {dismissedInsights.length > 0 && (
        <details>
          <summary>Dismissed insights</summary>
          <ul>
            {dismissedInsights.map((row) => (
              <li key={row.id}>
                <Link to={row.link}>{row.title}</Link>
                <button
                  disabled={change.isPending}
                  onClick={() =>
                    change.mutate({ id: row.id, dismissed: false })
                  }
                >
                  Restore
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
      {(change.isError || preference.isError) && (
        <p role="alert">Could not sync insight preferences.</p>
      )}
    </>
  )
}
