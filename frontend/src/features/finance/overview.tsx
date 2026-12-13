import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Link, useLocation } from "react-router"
import {
  Bar,
  BarChart,
  CartesianGrid,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"
import { read } from "@/services/auth"
import { Nav, QueryState } from "./pages"
import type { Catalog } from "./forms"
import { CalendarGrid } from "./calendar-grid"

type Period = { start: string; end: string }
type Report = {
  actual: Record<string, string>
  outstanding_bills: Record<string, string>
  active_policies: number
  subscription_monthly_estimate: Record<string, string>
  daily: { on: string; amount: string; currency: string }[]
  categories: { category_id: string; amount: string; currency: string }[]
  budgets: {
    id: string
    title: string
    spent: string
    remaining: string
    over_budget: boolean
    thresholds_reached: number[]
    currency: string
  }[]
}
type Event = {
  id: string
  on: string
  type: string
  event: string
  title: string
  status: string
  currency: string
  amount: string
}

function initial(): Period {
  const now = new Date()
  const day = (time: Date) =>
    [
      time.getFullYear(),
      String(time.getMonth() + 1).padStart(2, "0"),
      String(time.getDate()).padStart(2, "0"),
    ].join("-")
  return {
    start: day(new Date(now.getFullYear(), now.getMonth(), 1)),
    end: day(new Date(now.getFullYear(), now.getMonth() + 1, 0)),
  }
}

export function FinanceOverview() {
  const [period, setPeriod] = useState(initial)
  const [message, setMessage] = useState("")
  const [currency, setCurrency] = useState("")
  const [exporting, setExporting] = useState(false)
  const [eventType, setEventType] = useState("")
  const [eventStatus, setEventStatus] = useState("")
  const [eventCurrency, setEventCurrency] = useState("")
  const [calendarView, setCalendarView] = useState("month")
  const [selectedDate, setSelectedDate] = useState(initial().start)
  const location = useLocation()
  const calendar = location.pathname.endsWith("/calendar")
  const params = new URLSearchParams(period)
  const enabled = !!period.start && period.start <= period.end
  const navigateMonth = (delta: number) => {
    const anchor = new Date(period.start + "T12:00:00")
    if (!enabled) return
    const format = (value: Date) =>
      [
        value.getFullYear(),
        String(value.getMonth() + 1).padStart(2, "0"),
        String(value.getDate()).padStart(2, "0"),
      ].join("-")
    setPeriod({
      start: format(
        new Date(anchor.getFullYear(), anchor.getMonth() + delta, 1),
      ),
      end: format(
        new Date(anchor.getFullYear(), anchor.getMonth() + delta + 1, 0),
      ),
    })
  }
  const report = useQuery({
    queryKey: ["private", "finance", "reports", period],
    enabled: enabled && !calendar,
    queryFn: ({ signal }) => read<Report>("/finance/reports?" + params, signal),
  })
  const events = useQuery({
    queryKey: ["private", "finance", "calendar", period],
    enabled: enabled && calendar,
    queryFn: ({ signal }) =>
      read<{ entries: Event[]; truncated: boolean }>(
        "/finance/calendar?" + params,
        signal,
      ),
  })
  const currencies = Object.keys(report.data?.actual ?? {})
  const filteredEvents = (events.data?.entries ?? []).filter(
    (event) =>
      (!eventType || event.type === eventType) &&
      (!eventStatus || event.status === eventStatus) &&
      (!eventCurrency || event.currency === eventCurrency),
  )
  const selected = currencies.includes(currency) ? currency : currencies[0]
  const catalog = useQuery({
    queryKey: ["private", "finance", "catalog"],
    enabled: !calendar,
    queryFn: ({ signal }) => read<Catalog>("/finance/catalog", signal),
  })
  const categories = (report.data?.categories ?? [])
    .filter((row) => row.currency === selected)
    .map((row) => ({
      ...row,
      label:
        catalog.data?.expenses?.find(
          (category) => category.id === row.category_id,
        )?.label ?? row.category_id,
      value: Number(row.amount),
    }))
  async function download() {
    setMessage("")
    setExporting(true)
    try {
      const result = await fetch("/api/v1/finance/export?" + params, {
        credentials: "same-origin",
        cache: "no-store",
        signal: AbortSignal.timeout(12000),
      })
      if (
        !result.ok ||
        !result.headers.get("content-type")?.startsWith("text/csv")
      )
        throw new Error()
      const object = URL.createObjectURL(await result.blob())
      const element = document.createElement("a")
      element.href = object
      element.download = "lifevault-expenses.csv"
      element.click()
      window.setTimeout(() => URL.revokeObjectURL(object), 1000)
      setMessage("Export downloaded.")
    } catch {
      setMessage("Export failed. Check your session and date range.")
    } finally {
      setExporting(false)
    }
  }
  return (
    <section className="finance-page">
      <header>
        <h1>
          {calendar
            ? "Finance calendar"
            : location.pathname.endsWith("analytics")
              ? "Spending analytics"
              : "Personal finance"}
        </h1>
        <Nav />
      </header>
      <div className="finance-card">
        <div className="finance-controls">
          <label>
            From
            <input
              type="date"
              value={period.start}
              onChange={(e) => setPeriod({ ...period, start: e.target.value })}
            />
          </label>
          <label>
            Through
            <input
              type="date"
              min={period.start}
              value={period.end}
              onChange={(e) => setPeriod({ ...period, end: e.target.value })}
            />
          </label>
        </div>
        {!enabled && <p role="alert">Select a valid date range.</p>}
        {calendar && (
          <div className="finance-controls">
            <button
              type="button"
              disabled={!enabled}
              onClick={() => navigateMonth(-1)}
            >
              Previous month
            </button>
            <button type="button" onClick={() => setPeriod(initial())}>
              Today
            </button>
            <button
              type="button"
              disabled={!enabled}
              onClick={() => navigateMonth(1)}
            >
              Next month
            </button>
            <label>
              Event type
              <select
                value={eventType}
                onChange={(e) => setEventType(e.target.value)}
              >
                <option value="">All events</option>
                <option value="bills">Bills</option>
                <option value="insurance">Insurance</option>
                <option value="subscriptions">Subscriptions</option>
                <option value="expenses">Cash postings</option>
                <option value="deadlines">Custom deadlines</option>
              </select>
            </label>
            <label>
              View
              <select
                value={calendarView}
                onChange={(e) => setCalendarView(e.target.value)}
              >
                <option value="month">Month grid</option>
                <option value="agenda">Agenda</option>
              </select>
            </label>
            <label>
              Status
              <select
                value={eventStatus}
                onChange={(e) => setEventStatus(e.target.value)}
              >
                <option value="">All statuses</option>
                {[
                  ...new Set(
                    (events.data?.entries ?? []).map((entry) => entry.status),
                  ),
                ]
                  .sort()
                  .map((status) => (
                    <option key={status}>{status}</option>
                  ))}
              </select>
            </label>
            <label>
              Currency
              <select
                value={eventCurrency}
                onChange={(e) => setEventCurrency(e.target.value)}
              >
                <option value="">All currencies</option>
                {[
                  ...new Set(
                    (events.data?.entries ?? []).map((entry) => entry.currency),
                  ),
                ]
                  .filter(Boolean)
                  .sort()
                  .map((code) => (
                    <option key={code}>{code}</option>
                  ))}
              </select>
            </label>
          </div>
        )}
        {enabled && calendar && (
          <>
            <QueryState
              pending={events.isPending}
              error={events.error}
              retry={() => void events.refetch()}
            />
            {events.data && calendarView === "month" && (
              <CalendarGrid
                start={period.start}
                selected={selectedDate}
                choose={setSelectedDate}
                events={filteredEvents}
              />
            )}
            {events.data &&
              calendarView === "agenda" &&
              (filteredEvents.length ? (
                <ul>
                  {filteredEvents.map((row) => (
                    <li key={row.id + row.event}>
                      <Link to={"/app/" + row.type + "/" + row.id}>
                        {row.title}
                      </Link>
                      <span>
                        {row.on} ? {row.event.replaceAll("_", " ")} ?{" "}
                        {row.currency} {row.amount}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p>No finance events in this period.</p>
              ))}
            {events.data?.truncated && (
              <p>Narrow the date range to see all events.</p>
            )}
          </>
        )}
        {enabled && !calendar && (
          <>
            <QueryState
              pending={report.isPending}
              error={report.error}
              retry={() => void report.refetch()}
            />
            {report.data && (
              <>
                <h2>Net recorded spending</h2>
                {currencies.length ? (
                  <ul>
                    {Object.entries(report.data.actual).map(([code, value]) => (
                      <li key={code}>
                        <span>{code}</span>
                        <strong>{value}</strong>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p>No cash postings in this period.</p>
                )}
                {selected && (
                  <>
                    <label>
                      Chart currency{" "}
                      <select
                        value={selected}
                        onChange={(e) => setCurrency(e.target.value)}
                      >
                        {currencies.map((code) => (
                          <option key={code}>{code}</option>
                        ))}
                      </select>
                    </label>
                    <div aria-hidden="true" className="finance-chart">
                      <ResponsiveContainer width="100%" height={220}>
                        <BarChart
                          data={report.data.daily
                            .filter((d) => d.currency === selected)
                            .map((d) => ({ ...d, amount: Number(d.amount) }))}
                        >
                          <CartesianGrid strokeDasharray="3 3" />
                          <XAxis dataKey="on" />
                          <YAxis />
                          <Tooltip />
                          <Bar
                            dataKey="amount"
                            fill="#be185d"
                            isAnimationActive={false}
                          />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                    <details>
                      <summary>Daily spending values</summary>
                      <ul>
                        {report.data.daily
                          .filter((d) => d.currency === selected)
                          .map((d) => (
                            <li key={d.on}>
                              {d.on}
                              <strong>{d.amount}</strong>
                            </li>
                          ))}
                      </ul>
                    </details>
                    <h2>Spending by category</h2>
                    {categories.some((row) => row.value > 0) && (
                      <div className="finance-chart" aria-hidden="true">
                        <ResponsiveContainer width="100%" height={220}>
                          <PieChart>
                            <Pie
                              data={categories.filter((row) => row.value > 0)}
                              dataKey="value"
                              nameKey="label"
                              innerRadius={45}
                              outerRadius={82}
                              fill="#be185d"
                              isAnimationActive={false}
                            />
                            <Tooltip />
                          </PieChart>
                        </ResponsiveContainer>
                      </div>
                    )}
                    <ul>
                      {categories.map((row) => (
                        <li key={row.category_id}>
                          {row.label}
                          <strong>{row.amount}</strong>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
                <h2>Outstanding bills</h2>
                {Object.entries(report.data.outstanding_bills).length ? (
                  <ul>
                    {Object.entries(report.data.outstanding_bills).map(
                      ([code, value]) => (
                        <li key={code}>
                          {code}
                          <strong>{value}</strong>
                        </li>
                      ),
                    )}
                  </ul>
                ) : (
                  <p>No open bills.</p>
                )}
                <p>
                  <Link to="/app/insurance">Active insurance policies</Link> ·{" "}
                  {report.data.active_policies}
                </p>
                <h2>Estimated monthly subscription cost</h2>
                <ul>
                  {Object.entries(
                    report.data.subscription_monthly_estimate,
                  ).map(([code, value]) => (
                    <li key={code}>
                      {code}
                      <strong>{value}</strong>
                    </li>
                  ))}
                </ul>
                {Object.keys(report.data.subscription_monthly_estimate)
                  .length === 0 && <p>No active subscriptions.</p>}
                <h2>Budgets</h2>
                {report.data.budgets.length ? (
                  <ul>
                    {report.data.budgets.map((b) => (
                      <li key={b.id}>
                        <Link to={"/app/budgets/" + b.id}>{b.title}</Link>
                        <span>
                          {b.currency} {b.spent} spent ? {b.remaining} remaining
                          {b.over_budget ? " · Over budget" : ""}
                          {b.thresholds_reached.length > 0 &&
                            " · Warnings reached: " +
                              b.thresholds_reached.join("%, ") +
                              "%"}
                        </span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p>No budgets for this period.</p>
                )}
                <details>
                  <summary>Export expenses</summary>
                  <p>This CSV contains private financial information.</p>
                  <button disabled={exporting} onClick={() => void download()}>
                    {exporting ? "Exporting?" : "Download CSV"}
                  </button>
                  {message && <p role="status">{message}</p>}
                </details>
              </>
            )}
          </>
        )}
      </div>
    </section>
  )
}
